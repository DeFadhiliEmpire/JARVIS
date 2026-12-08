
import os
import re
from pathlib import Path


# =========================================================
# CONFIGURATION
# =========================================================

AUTHORIZED_PROJECTS = {
    "pos-backend": Path(
        r"C:\Users\moses\OneDrive\Desktop\pos-backend"
    ),
    "pos-frontend": Path(
        r"C:\Users\moses\OneDrive\Desktop\POS-Frontend\POS"
    ),
}

ALLOWED_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx",
    ".json", ".md", ".txt", ".html",
    ".css", ".scss", ".yml", ".yaml",
    ".sql", ".prisma",
}

IGNORED_DIRECTORIES = {
    "node_modules", ".git", ".venv", "venv",
    "__pycache__", "dist", "build", "coverage",
    ".next", ".vite", "vendor",
}

IGNORED_FILENAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "secrets.json",
    "credentials.json",
    "service-account.json",
    "id_rsa",
    "id_ed25519",
    "credentials",
    "secrets",
}

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be",
    "by", "can", "do", "does", "for", "from",
    "how", "i", "in", "is", "it", "me", "of",
    "on", "or", "the", "this", "to", "was",
    "what", "when", "where", "which", "who",
    "why", "with", "you", "your", "my",
    "explain", "show", "tell", "describe",
    "please", "exactly", "complete", "implementation",
    "work", "works", "working", "code",
}

MAX_FILE_SIZE = 200_000
MAX_FILES_TO_SCAN = 5000
MAX_RESULTS = 5
MAX_SNIPPET_LENGTH = 1000

# Context retrieval limits.
MAX_CHARS_PER_FILE = 5500
MAX_TOTAL_CONTEXT_CHARS = 9000
MAX_MATCHING_LINES_PER_FILE = 24
MAX_CONTEXT_FILES = 10

MAX_QUERY_LENGTH = 1000

# Function-aware retrieval limits.
MAX_BLOCKS_PER_FILE = 6
MAX_BLOCK_SEARCH_LINES = 20
MAX_FALLBACK_CONTEXT_LINES = 5


# =========================================================
# QUERY NORMALIZATION
# =========================================================

def normalize_search_text(value):
    """
    Normalize natural language and source-code identifiers.

    Examples:
        refreshAccessToken -> refresh access token
        refresh_token      -> refresh token
        JWTRefreshToken    -> jwt refresh token
    """

    if not isinstance(value, str):
        return ""

    value = re.sub(
        r"([a-z0-9])([A-Z])",
        r"\1 \2",
        value
    )

    value = re.sub(
        r"([A-Z]+)([A-Z][a-z])",
        r"\1 \2",
        value
    )

    value = re.sub(r"[_\-./\\]", " ", value)

    value = re.sub(
        r"[^a-zA-Z0-9\s]",
        " ",
        value
    )

    return re.sub(r"\s+", " ", value).strip().lower()


def extract_search_terms(query):
    """
    Extract distinct useful terms from a search query.
    """

    if not isinstance(query, str):
        raise ValueError("Search query must be a string.")

    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError("Search query is too long.")

    normalized = normalize_search_text(query)

    tokens = normalized.split()

    terms = []

    for token in tokens:

        if token in STOPWORDS:
            continue

        if len(token) < 2:
            continue

        if token not in terms:
            terms.append(token)

    return terms


def term_matches_text(term, text):
    """
    Match a complete normalized term rather than an arbitrary
    substring.
    """

    if not term or not text:
        return False

    pattern = (
        r"(?<![a-z0-9])"
        + re.escape(term)
        + r"(?![a-z0-9])"
    )

    return re.search(pattern, text) is not None


def get_matched_terms(terms, text):
    normalized = normalize_search_text(text)

    return [
        term
        for term in terms
        if term_matches_text(term, normalized)
    ]


# =========================================================
# SECURITY
# =========================================================

def get_authorized_project(project_name):
    """
    Return an explicitly authorized project directory.
    """

    if project_name not in AUTHORIZED_PROJECTS:
        raise ValueError("Project is not authorized.")

    root = AUTHORIZED_PROJECTS[project_name].resolve()

    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(
            f"Project directory not found: {root}"
        )

    return root


def _has_symlink_component(file_path, project_root):
    """
    Reject a path if any component below the authorized root
    is a symbolic link.
    """

    try:
        relative = file_path.relative_to(project_root)

        current = project_root

        for part in relative.parts:
            current = current / part

            if current.is_symlink():
                return True

        return False

    except (ValueError, OSError):
        return True


def is_safe_file(file_path, project_root):
    """
    Verify that a file belongs to an authorized project
    and meets the read-only file restrictions.

    Does not execute or modify files.
    """

    try:
        file_path = Path(file_path)
        project_root = Path(project_root).resolve()

        # Reject symbolic links in the path.
        if _has_symlink_component(file_path, project_root):
            return False

        resolved = file_path.resolve()

        # Reject files outside the authorized root.
        resolved.relative_to(project_root)

        if not resolved.is_file():
            return False

        if resolved.suffix.lower() not in ALLOWED_EXTENSIONS:
            return False

        filename = resolved.name.lower()

        # Block environment files.
        if filename == ".env" or filename.startswith(".env."):
            return False

        if filename in IGNORED_FILENAMES:
            return False

        if resolved.stat().st_size > MAX_FILE_SIZE:
            return False

        return True

    except (ValueError, OSError, PermissionError):
        return False


# =========================================================
# PROJECT FILE DISCOVERY
# =========================================================

def discover_project_files(project_name):
    """
    Discover readable source files inside an authorized project.

    Does not follow symbolic links or enter ignored directories.
    """

    root = get_authorized_project(project_name)

    discovered = []

    for current_root, directories, filenames in os.walk(
        root,
        followlinks=False
    ):

        directories[:] = [
            directory
            for directory in directories
            if (
                directory.lower() not in IGNORED_DIRECTORIES
                and not (
                    Path(current_root) / directory
                ).is_symlink()
            )
        ]

        for filename in filenames:

            file_path = Path(current_root) / filename

            if not is_safe_file(file_path, root):
                continue

            discovered.append(file_path)

            if len(discovered) >= MAX_FILES_TO_SCAN:
                return discovered

    return discovered


# =========================================================
# PROJECT OVERVIEW
# =========================================================

def get_project_overview():
    """
    Return a summary of authorized project structures.
    """

    overview = {}

    for project_name in AUTHORIZED_PROJECTS:

        try:
            files = discover_project_files(project_name)

            extension_counts = {}

            for file_path in files:

                extension = file_path.suffix.lower()

                extension_counts[extension] = (
                    extension_counts.get(extension, 0) + 1
                )

            overview[project_name] = {
                "status": "available",
                "file_count": len(files),
                "file_types": extension_counts,
            }

        except (FileNotFoundError, ValueError, OSError) as error:

            overview[project_name] = {
                "status": "unavailable",
                "error": str(error),
            }

    return overview


# =========================================================
# FILE READING
# =========================================================

def read_project_file(file_path, project_root):
    """
    Safely read a project file.

    Enforces the file-size limit again while reading.
    """

    if not is_safe_file(file_path, project_root):
        return None

    try:
        with open(file_path, "rb") as file:
            raw_content = file.read(MAX_FILE_SIZE + 1)

        if len(raw_content) > MAX_FILE_SIZE:
            return None

        return raw_content.decode(
            "utf-8",
            errors="replace"
        )

    except (OSError, UnicodeError, PermissionError):
        return None


# =========================================================
# SEARCH SCORING
# =========================================================

def calculate_file_score(
    query,
    terms,
    file_path,
    lines
):
    """
    Calculate keyword relevance for a source file.

    This score is a search-ranking measure, not proof that
    a file implements the requested functionality.
    """

    if not terms:
        return 0, []

    matching_lines = []
    found_terms = set()

    normalized_lines = [
        normalize_search_text(line)
        for line in lines
    ]

    full_text = " ".join(normalized_lines)

    for line_number, line in enumerate(lines, start=1):

        normalized_line = normalized_lines[line_number - 1]

        matched_terms = [
            term
            for term in terms
            if term_matches_text(term, normalized_line)
        ]

        if matched_terms:

            found_terms.update(matched_terms)

            line_score = sum(
                min(len(term), 10)
                for term in matched_terms
            )

            matching_lines.append({
                "line_number": line_number,
                "line": line.strip(),
                "matched_terms": matched_terms,
                "score": line_score,
            })

    if not matching_lines:
        return 0, []

    coverage_score = (
        len(found_terms) / len(terms)
    ) * 100

    normalized_query = normalize_search_text(query)

    phrase_score = (
        30
        if normalized_query
        and normalized_query in full_text
        else 0
    )

    normalized_filename = normalize_search_text(
        file_path.stem
    )

    filename_matches = [
        term
        for term in terms
        if term_matches_text(term, normalized_filename)
    ]

    filename_score = sum(
        min(len(term), 10) * 3
        for term in filename_matches
    )

    # Reward source files that contain several relevant concepts.
    line_score = min(
        sum(item["score"] for item in matching_lines),
        50
    )

    score = (
        coverage_score
        + phrase_score
        + filename_score
        + line_score
    )

    return round(score, 2), matching_lines


# =========================================================
# SOURCE CODE SEARCH
# =========================================================

def search_project(
    query,
    project_name=None,
    max_results=MAX_RESULTS
):
    """
    Search authorized project files using keyword matching.

    Searches all authorized projects if project_name is None.
    """

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query cannot be empty.")

    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError("Search query is too long.")

    if project_name is not None:

        if project_name not in AUTHORIZED_PROJECTS:
            raise ValueError("Project is not authorized.")

        projects = [project_name]

    else:
        projects = list(AUTHORIZED_PROJECTS.keys())

    terms = extract_search_terms(query)

    if not terms:
        return []

    try:
        max_results = int(max_results)
    except (TypeError, ValueError):
        max_results = MAX_RESULTS

    max_results = max(
        1,
        min(max_results, MAX_CONTEXT_FILES)
    )

    results = []

    for name in projects:

        root = get_authorized_project(name)

        files = discover_project_files(name)

        for file_path in files:

            if not is_safe_file(file_path, root):
                continue

            content = read_project_file(file_path, root)

            if content is None:
                continue

            lines = content.splitlines()

            score, matches = calculate_file_score(
                query=query,
                terms=terms,
                file_path=file_path,
                lines=lines
            )

            if not matches:
                continue

            first_match = max(
                matches,
                key=lambda item: item["score"]
            )

            snippet = first_match["line"]

            if len(snippet) > MAX_SNIPPET_LENGTH:
                snippet = (
                    snippet[:MAX_SNIPPET_LENGTH] + "..."
                )

            relative_path = file_path.relative_to(root)

            results.append({
                "project": name,
                "file": str(relative_path),
                "absolute_path": str(file_path),
                "score": score,
                "match_count": len(matches),
                "matched_terms": sorted({
                    term
                    for match in matches
                    for term in match["matched_terms"]
                }),
                "first_match_line": first_match["line_number"],
                "snippet": snippet,
            })

    results.sort(
        key=lambda item: (
            item["score"],
            item["match_count"]
        ),
        reverse=True
    )

    return results[:max_results]


# =========================================================
# JAVASCRIPT / TYPESCRIPT BLOCK DETECTION
# =========================================================

def _find_opening_brace(lines, start_index, search_limit=15):
    """
    Find the first opening brace following a declaration.

    Searches a limited number of lines to avoid treating an
    unrelated later block as part of the declaration.
    """

    end_index = min(
        len(lines),
        start_index + search_limit
    )

    for index in range(start_index, end_index):

        position = lines[index].find("{")

        if position >= 0:
            return index, position

    return None


def _find_matching_brace(lines, opening_line, opening_column):
    """
    Find the closing brace corresponding to an opening brace.

    Handles ordinary single-line and multiline strings,
    comments and template literals.

    This is a lightweight structural scanner, not a complete
    JavaScript or TypeScript parser.
    """

    text = "\n".join(lines)

    offsets = []
    current_offset = 0

    for line in lines:
        offsets.append(current_offset)
        current_offset += len(line) + 1

    if opening_line >= len(offsets):
        return None

    start_position = (
        offsets[opening_line] + opening_column
    )

    depth = 0
    state = "normal"
    escaped = False

    index = start_position

    while index < len(text):

        char = text[index]
        next_char = (
            text[index + 1]
            if index + 1 < len(text)
            else ""
        )

        if state == "line_comment":

            if char == "\n":
                state = "normal"

            index += 1
            continue

        if state == "block_comment":

            if char == "*" and next_char == "/":
                state = "normal"
                index += 2
                continue

            index += 1
            continue

        if state in {"single", "double", "template"}:

            if escaped:
                escaped = False

            elif char == "\\":
                escaped = True

            elif (
                state == "single" and char == "'"
            ):
                state = "normal"

            elif (
                state == "double" and char == '"'
            ):
                state = "normal"

            elif (
                state == "template" and char == "`"
            ):
                state = "normal"

            index += 1
            continue

        # Normal JavaScript/TypeScript code.

        if char == "/" and next_char == "/":
            state = "line_comment"
            index += 2
            continue

        if char == "/" and next_char == "*":
            state = "block_comment"
            index += 2
            continue

        if char == "'":
            state = "single"
            index += 1
            continue

        if char == '"':
            state = "double"
            index += 1
            continue

        if char == "`":
            state = "template"
            index += 1
            continue

        if char == "{":
            depth += 1

        elif char == "}":

            depth -= 1

            if depth == 0:

                closing_position = index

                closing_line = (
                    text.count("\n", 0, closing_position)
                )

                return closing_line

        index += 1

    return None


def _is_js_declaration(line):
    """
    Identify likely JavaScript/TypeScript function,
    class, method, arrow-function or route declarations.
    """

    patterns = [
        r"\bfunction\b",
        r"\bclass\s+[A-Za-z_$]",
        r"\b(?:const|let|var)\s+[A-Za-z_$][\w$]*\s*=",
        r"=>",
        r"\b(?:async\s+)?(?:get|post|put|patch|delete|options)\s*\(",
        r"\b(?:router|app)\.(?:get|post|put|patch|delete|use)\s*\(",
    ]

    return any(
        re.search(pattern, line)
        for pattern in patterns
    )


def _extract_js_blocks(lines):
    """
    Extract likely complete JavaScript/TypeScript blocks.

    Includes:
        function declarations
        class declarations
        arrow functions with block bodies
        methods
        Express/router route handlers

    A block is only considered complete when its matching
    closing brace is found.
    """

    blocks = []

    for index, line in enumerate(lines):

        if not _is_js_declaration(line):
            continue

        opening = _find_opening_brace(
            lines,
            index,
            MAX_BLOCK_SEARCH_LINES
        )

        if opening is None:
            continue

        opening_line, opening_column = opening

        closing_line = _find_matching_brace(
            lines,
            opening_line,
            opening_column
        )

        if closing_line is None:
            continue

        if closing_line < opening_line:
            continue

        # Avoid duplicate declarations beginning on the same
        # line or inside an already captured outer block.
        candidate = {
            "start": index,
            "end": closing_line,
            "kind": "javascript_block",
            "complete": True,
        }

        duplicate = False

        for existing in blocks:

            if (
                existing["start"] <= candidate["start"]
                and existing["end"] >= candidate["end"]
            ):
                duplicate = True
                break

        if not duplicate:
            blocks = [
                existing
                for existing in blocks
                if not (
                    candidate["start"] <= existing["start"]
                    and candidate["end"] >= existing["end"]
                )
            ]

            blocks.append(candidate)

    return blocks


# =========================================================
# PYTHON BLOCK DETECTION
# =========================================================

def _leading_indent(line):
    return len(line) - len(line.lstrip(" \t"))


def _extract_python_blocks(lines):
    """
    Extract Python functions, async functions and classes
    using indentation boundaries.

    Decorators are included when present.
    """

    blocks = []

    declaration_pattern = re.compile(
        r"^\s*(?:async\s+def|def|class)\s+"
    )

    for index, line in enumerate(lines):

        if not declaration_pattern.match(line):
            continue

        indent = _leading_indent(line)

        start = index

        # Include decorators immediately above the declaration.
        while start > 0:

            previous = lines[start - 1]

            if previous.strip().startswith("@"):
                start -= 1
            else:
                break

        end = len(lines)

        for next_index in range(index + 1, len(lines)):

            next_line = lines[next_index]

            if not next_line.strip():
                continue

            if next_line.lstrip().startswith("#"):
                continue

            next_indent = _leading_indent(next_line)

            if next_indent <= indent:
                end = next_index
                break

        blocks.append({
            "start": start,
            "end": end - 1,
            "kind": "python_block",
            "complete": True,
        })

    return blocks


# =========================================================
# FUNCTION-AWARE RETRIEVAL
# =========================================================

def extract_code_blocks(file_path, lines):
    """
    Extract recognizable code blocks based on file extension.

    Returns an empty list when no supported block structure
    can be recognized.
    """

    extension = Path(file_path).suffix.lower()

    if extension == ".py":
        return _extract_python_blocks(lines)

    if extension in {
        ".js", ".jsx", ".ts", ".tsx"
    }:
        return _extract_js_blocks(lines)

    return []


def score_code_block(block, lines, terms, file_path):
    """
    Score a complete code block against query terms.

    Function and class names receive additional relevance
    when their identifiers match the query.
    """

    block_lines = lines[
        block["start"]:block["end"] + 1
    ]

    block_text = "\n".join(block_lines)

    matched_terms = get_matched_terms(
        terms,
        block_text
    )

    if not matched_terms:
        return 0, []

    coverage = (
        len(matched_terms) / len(terms)
    ) * 100

    # Give identifiers in declarations extra weight.
    declaration_text = "\n".join(
        block_lines[:min(5, len(block_lines))]
    )

    declaration_matches = get_matched_terms(
        terms,
        declaration_text
    )

    declaration_score = len(
        declaration_matches
    ) * 15

    filename_matches = get_matched_terms(
        terms,
        Path(file_path).stem
    )

    filename_score = len(filename_matches) * 10

    # Prefer smaller relevant blocks over entire large files.
    size_penalty = min(
        len(block_lines) / 100,
        15
    )

    score = (
        coverage
        + declaration_score
        + filename_score
        - size_penalty
    )

    return round(score, 2), matched_terms


def select_relevant_blocks(
    lines,
    terms,
    file_path,
    max_blocks=MAX_BLOCKS_PER_FILE
):
    """
    Select relevant complete code blocks.

    When nested blocks overlap, prefer the outer block when
    it contains the relevant inner block. This helps retain
    surrounding route or component logic.

    Returns:
        selected_blocks, found_recognizable_blocks
    """

    blocks = extract_code_blocks(
        file_path,
        lines
    )

    if not blocks:
        return [], False

    ranked = []

    for block in blocks:

        score, matched_terms = score_code_block(
            block,
            lines,
            terms,
            file_path
        )

        if score <= 0:
            continue

        ranked.append({
            **block,
            "score": score,
            "matched_terms": matched_terms,
        })

    ranked.sort(
        key=lambda item: (
            item["score"],
            item["end"] - item["start"]
        ),
        reverse=True
    )

    selected = []

    for candidate in ranked:

        overlaps = False

        for existing in selected:

            # Avoid returning duplicate nested source blocks.
            if (
                existing["start"] <= candidate["start"]
                and existing["end"] >= candidate["end"]
            ):
                overlaps = True
                break

        if overlaps:
            continue

        selected.append(candidate)

        if len(selected) >= max_blocks:
            break

    selected.sort(
        key=lambda item: item["start"]
    )

    return selected, True


# =========================================================
# CONTEXT LINE SELECTION
# =========================================================

def select_relevant_ranges(
    lines,
    terms,
    context_lines=3
):
    """
    Select relevant source-code lines and surrounding context.

    Returns merged ranges using zero-based, end-exclusive
    indexes. Preserves the original function interface.
    """

    matching_lines = []

    for index, line in enumerate(lines):

        normalized_line = normalize_search_text(line)

        matched_terms = [
            term
            for term in terms
            if term_matches_text(term, normalized_line)
        ]

        if matched_terms:

            score = sum(
                min(len(term), 10)
                for term in matched_terms
            )

            matching_lines.append({
                "index": index,
                "score": score,
            })

    if not matching_lines:
        return []

    ranked_lines = sorted(
        matching_lines,
        key=lambda item: (
            item["score"],
            -item["index"]
        ),
        reverse=True
    )

    ranked_lines = ranked_lines[
        :MAX_MATCHING_LINES_PER_FILE
    ]

    selected_indices = sorted(
        item["index"]
        for item in ranked_lines
    )

    ranges = []

    for index in selected_indices:

        start = max(0, index - context_lines)

        end = min(
            len(lines),
            index + context_lines + 1
        )

        if ranges and start <= ranges[-1][1]:

            ranges[-1] = (
                ranges[-1][0],
                max(ranges[-1][1], end)
            )

        else:
            ranges.append((start, end))

    return ranges


# =========================================================
# CONTEXT FORMATTING
# =========================================================

def format_source_range(lines, start, end):
    """
    Format a source-code range with original line numbers.
    """

    return "\n".join(
        f"{line_number + 1}: {lines[line_number]}"
        for line_number in range(start, end)
    )


def format_source_block(lines, block):
    """
    Format a complete code block using original line numbers.
    """

    return format_source_range(
        lines,
        block["start"],
        block["end"] + 1
    )


def truncate_at_line_boundary(text, max_chars):
    """
    Truncate text without cutting through a source-code line.

    Returns:
        (truncated_text, was_truncated)
    """

    if len(text) <= max_chars:
        return text, False

    shortened = text[:max_chars]

    last_newline = shortened.rfind("\n")

    if last_newline > 0:
        shortened = shortened[:last_newline]

    return shortened, True


def _get_included_ranges(code):
    """
    Recover original source line ranges from formatted code.
    """

    line_numbers = []

    for line in code.splitlines():

        match = re.match(r"^(\d+):", line)

        if match:
            line_numbers.append(
                int(match.group(1))
            )

    ranges = []

    for line_number in line_numbers:

        if (
            ranges
            and line_number == ranges[-1][1] + 1
        ):
            ranges[-1][1] = line_number

        else:
            ranges.append([
                line_number,
                line_number
            ])

    return ranges


# =========================================================
# PROJECT CONTEXT RETRIEVAL
# =========================================================

def get_project_context(
    query,
    project_name=None,
    max_files=3,
    context_lines=5,
    max_total_chars=MAX_TOTAL_CONTEXT_CHARS
):
    """
    Retrieve relevant source-code sections for an AI model.

    Retrieval strategy:

    1. Search authorized project files.
    2. Identify complete functions, methods, classes and
       route handlers.
    3. Rank matching code blocks.
    4. Retrieve complete relevant blocks when possible.
    5. Fall back to matching lines and surrounding context
       when a recognizable block cannot be found.
    6. Report incomplete retrieval explicitly.

    Returns the existing context interface, with additional
    metadata describing block retrieval.
    """

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query cannot be empty.")

    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError("Search query is too long.")

    try:
        max_files = int(max_files)
        context_lines = int(context_lines)
        max_total_chars = int(max_total_chars)

    except (TypeError, ValueError):
        raise ValueError(
            "Context limits must be valid integers."
        )

    max_files = max(
        1,
        min(max_files, MAX_CONTEXT_FILES)
    )

    context_lines = max(
        0,
        min(context_lines, 10)
    )

    max_total_chars = max(
        500,
        min(max_total_chars, MAX_TOTAL_CONTEXT_CHARS)
    )

    terms = extract_search_terms(query)

    if not terms:
        return {
            "query": query,
            "files_found": 0,
            "context": [],
            "total_characters": 0,
            "truncated": False,
        }

    results = search_project(
        query,
        project_name=project_name,
        max_results=max_files
    )

    context_sections = []
    total_chars = 0
    overall_truncated = False

    for result in results:

        if total_chars >= max_total_chars:
            overall_truncated = True
            break

        project = result["project"]

        root = get_authorized_project(project)

        relative_path = Path(result["file"])

        # Reject absolute paths and traversal attempts.
        if (
            relative_path.is_absolute()
            or ".." in relative_path.parts
        ):
            continue

        file_path = root / relative_path

        if not is_safe_file(file_path, root):
            continue

        content = read_project_file(file_path, root)

        if content is None:
            continue

        lines = content.splitlines()

        # -------------------------------------------------
        # STEP 1: Try complete function/block retrieval.
        # -------------------------------------------------

        selected_blocks, blocks_recognized = (
            select_relevant_blocks(
                lines=lines,
                terms=terms,
                file_path=file_path,
            )
        )

        code_parts = []
        block_metadata = []

        if selected_blocks:

            for block in selected_blocks:

                formatted = format_source_block(
                    lines,
                    block
                )

                if not formatted.strip():
                    continue

                code_parts.append(formatted)

                block_metadata.append({
                    "kind": block["kind"],
                    "start_line": block["start"] + 1,
                    "end_line": block["end"] + 1,
                    "complete": block["complete"],
                    "relevance_score": block["score"],
                    "matched_terms": block["matched_terms"],
                })

            code = "\n\n...\n\n".join(code_parts)

            retrieval_method = "complete_code_blocks"

        else:

            # -------------------------------------------------
            # STEP 2: Fall back to matching lines.
            # -------------------------------------------------

            ranges = select_relevant_ranges(
                lines=lines,
                terms=terms,
                context_lines=context_lines
            )

            if not ranges:
                continue

            sections = [
                format_source_range(lines, start, end)
                for start, end in ranges
            ]

            code = "\n\n...\n\n".join(sections)

            retrieval_method = "matching_line_fallback"

        if not code.strip():
            continue

        # -------------------------------------------------
        # STEP 3: Enforce per-file and total context limits.
        # -------------------------------------------------

        remaining = max_total_chars - total_chars

        file_budget = min(
            MAX_CHARS_PER_FILE,
            remaining
        )

        code, file_truncated = truncate_at_line_boundary(
            code,
            file_budget
        )

        if not code.strip():
            continue

        included_ranges = _get_included_ranges(code)

        if not included_ranges:
            continue

        # A file may have complete blocks detected but the
        # output may still be cut by the context-size limit.
        complete_blocks_retrieved = (
            retrieval_method == "complete_code_blocks"
            and not file_truncated
        )

        context_sections.append({
            "project": project,
            "file": result["file"],
            "relevance_score": result["score"],
            "matched_terms": result["matched_terms"],
            "code": code,
            "included_ranges": included_ranges,
            "truncated": file_truncated,
            "retrieval_method": retrieval_method,
            "blocks_recognized": blocks_recognized,
            "blocks": block_metadata,
            "complete_blocks_retrieved": (
                complete_blocks_retrieved
            ),
        })

        total_chars += len(code)

        if file_truncated:
            overall_truncated = True

    if (
        results
        and len(context_sections) < len(results)
    ):
        # Some candidate files may have been skipped because
        # they could not be read or no usable source was found.
        overall_truncated = overall_truncated or (
            total_chars >= max_total_chars
        )

    return {
        "query": query,
        "files_found": len(context_sections),
        "context": context_sections,
        "total_characters": total_chars,
        "truncated": overall_truncated,
    }
