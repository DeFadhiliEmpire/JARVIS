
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
}

MAX_FILE_SIZE = 200_000
MAX_FILES_TO_SCAN = 5000
MAX_RESULTS = 5
MAX_SNIPPET_LENGTH = 1000

# Context retrieval limits.
MAX_CHARS_PER_FILE = 3500
MAX_TOTAL_CONTEXT_CHARS = 9000
MAX_MATCHING_LINES_PER_FILE = 24
MAX_CONTEXT_FILES = 10

MAX_QUERY_LENGTH = 1000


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

    CamelCase and snake_case identifiers are normalized.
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

    This prevents 'auth' from matching 'authentication'
    unless the source also contains the exact term.
    """

    if not term or not text:
        return False

    pattern = (
        r"(?<![a-z0-9])"
        + re.escape(term)
        + r"(?![a-z0-9])"
    )

    return re.search(pattern, text) is not None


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


def is_safe_file(file_path, project_root):
    """
    Verify that a file belongs to an authorized project
    and meets the read-only file restrictions.

    Does not execute or modify files.
    """

    try:
        file_path = Path(file_path)
        project_root = Path(project_root).resolve()

        # Reject symbolic links.
        if file_path.is_symlink():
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

    Enforces the file-size limit again while reading to avoid
    relying only on an earlier file-size check.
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

    More specific terms receive greater weight.

    The score is a search-ranking measure, NOT proof that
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

            # Longer, more distinctive terms contribute more.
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

    # Coverage rewards files containing several query concepts.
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

    filename_score = sum(
        min(len(term), 10) * 2
        for term in terms
        if term_matches_text(term, normalized_filename)
    )

    # Reward lines containing multiple relevant concepts.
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

            first_match = matches[0]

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
# CONTEXT LINE SELECTION
# =========================================================

def select_relevant_ranges(
    lines,
    terms,
    context_lines=3
):
    """
    Select relevant source-code lines and surrounding context.

    Prioritizes lines containing more specific query terms.

    Returns merged ranges using zero-based, end-exclusive
    indexes, preserving the original function interface.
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

    # Select the strongest matching lines first.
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

    Returns:
    {
        "query": "...",
        "files_found": 2,
        "context": [
            {
                "project": "pos-backend",
                "file": "routes/auth.js",
                "relevance_score": 120,
                "matched_terms": ["refresh", "token"],
                "code": "...",
                "included_ranges": [[10, 30]],
                "truncated": false
            }
        ],
        "total_characters": 3000,
        "truncated": false
    }

    Important:
    - Only reads authorized project files.
    - Does not execute project code.
    - Does not modify project files.
    - Does not claim that keyword matches prove functionality.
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

        # Track the source ranges that survived truncation.
        included_line_numbers = []

        for line in code.splitlines():

            match = re.match(r"^(\d+):", line)

            if match:
                included_line_numbers.append(
                    int(match.group(1))
                )

        included_ranges = []

        for line_number in included_line_numbers:

            if (
                included_ranges
                and line_number == included_ranges[-1][1] + 1
            ):
                included_ranges[-1][1] = line_number

            else:
                included_ranges.append([
                    line_number,
                    line_number
                ])

        context_sections.append({
            "project": project,
            "file": result["file"],
            "relevance_score": result["score"],
            "matched_terms": result["matched_terms"],
            "code": code,
            "included_ranges": included_ranges,
            "truncated": file_truncated,
        })

        total_chars += len(code)

        if file_truncated:
            overall_truncated = True

    return {
        "query": query,
        "files_found": len(context_sections),
        "context": context_sections,
        "total_characters": total_chars,
        "truncated": overall_truncated,
    }
