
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
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".json",
    ".md",
    ".txt",
    ".html",
    ".css",
    ".scss",
    ".yml",
    ".yaml",
    ".sql",
    ".prisma",
}

IGNORED_DIRECTORIES = {
    "node_modules",
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    "coverage",
    ".next",
    ".vite",
    "vendor",
}

IGNORED_FILENAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "secrets.json",
    "credentials.json",
    "service-account.json",
}

# Words that usually add little search value.
STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "can",
    "do",
    "does",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "me",
    "of",
    "on",
    "or",
    "the",
    "this",
    "to",
    "was",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "with",
    "you",
    "your",
}

MAX_FILE_SIZE = 200_000
MAX_FILES_TO_SCAN = 5000
MAX_RESULTS = 5
MAX_SNIPPET_LENGTH = 1000

MAX_CHARS_PER_FILE = 2500
MAX_TOTAL_CONTEXT_CHARS = 9000
MAX_MATCHING_LINES_PER_FILE = 12
MAX_CONTEXT_FILES = 10


# =========================================================
# QUERY UTILITIES
# =========================================================

def extract_search_terms(query):
    """
    Extract useful search terms from a user query.

    Removes common English stopwords while preserving
    technical terms such as refreshToken, JWT, and auth.
    """

    if not isinstance(query, str):
        raise ValueError("Search query must be a string.")

    tokens = re.findall(
        r"[a-zA-Z0-9_]+",
        query.lower()
    )

    terms = []

    for token in tokens:
        if token in STOPWORDS:
            continue

        if token not in terms:
            terms.append(token)

    return terms


# =========================================================
# SECURITY
# =========================================================

def get_authorized_project(project_name):
    """
    Return an authorized project directory.

    Only explicitly configured project names are accepted.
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
    and meets our read-only file restrictions.

    This function does not open or execute files.
    """

    try:
        file_path = Path(file_path)
        project_root = Path(project_root).resolve()

        # Do not follow symbolic links.
        if file_path.is_symlink():
            return False

        resolved = file_path.resolve()

        # Ensure the resolved file remains inside the project.
        resolved.relative_to(project_root)

        if not resolved.is_file():
            return False

        # Only allow explicitly approved file extensions.
        if resolved.suffix.lower() not in ALLOWED_EXTENSIONS:
            return False

        filename = resolved.name.lower()

        # Block every environment file:
        # .env, .env.local, .env.production, .env.test, etc.
        if filename == ".env" or filename.startswith(".env."):
            return False

        # Block known credential and dependency files.
        if filename in IGNORED_FILENAMES:
            return False

        # Block common private-key and credential filenames.
        if filename in {
            "id_rsa",
            "id_ed25519",
            "credentials",
            "secrets",
        }:
            return False

        # Enforce file-size limit.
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

    Ignored directories are excluded from traversal.
    Symbolic links are not followed.
    """

    root = get_authorized_project(project_name)

    discovered = []

    for current_root, directories, filenames in os.walk(
        root,
        followlinks=False
    ):

        # Exclude dependency, generated, and hidden metadata folders.
        directories[:] = [
            directory
            for directory in directories
            if directory.lower() not in IGNORED_DIRECTORIES
            and not (Path(current_root) / directory).is_symlink()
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
    Return a summary of the authorized project structures.

    Example:
    {
        "pos-backend": {
            "status": "available",
            "file_count": 34,
            "file_types": {
                ".js": 33,
                ".json": 1
            }
        }
    }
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

    Returns its text or None if it cannot be read safely.
    """

    if not is_safe_file(file_path, project_root):
        return None

    try:
        return Path(file_path).read_text(
            encoding="utf-8",
            errors="ignore"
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
    Calculate a relevance score for a source file.

    The score considers:
    - Number of distinct query terms found.
    - Exact query phrase matches.
    - Matching terms in the filename.
    - Number of matching lines.

    This is keyword relevance, not semantic understanding.
    """

    if not terms:
        return 0, []

    matching_lines = []
    found_terms = set()

    for line_number, line in enumerate(lines, start=1):

        lower_line = line.lower()

        matched_terms = [
            term
            for term in terms
            if term in lower_line
        ]

        if matched_terms:

            found_terms.update(matched_terms)

            matching_lines.append({
                "line_number": line_number,
                "line": line.strip(),
                "matched_terms": matched_terms,
            })

    if not matching_lines:
        return 0, []

    # Reward files containing more distinct query terms.
    coverage_score = (
        len(found_terms) / len(terms)
    ) * 100

    # Reward exact phrase matches.
    normalized_query = query.lower().strip()

    full_text = "\n".join(lines).lower()

    phrase_score = (
        30 if normalized_query in full_text else 0
    )

    # Reward useful filenames.
    filename = file_path.stem.lower()

    filename_score = sum(
        5 for term in terms if term in filename
    )

    # Give a small reward for multiple relevant lines.
    line_score = min(len(matching_lines), 20)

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

    This function only reads files.
    It does not execute or modify project code.

    If project_name is None, all authorized projects
    are searched.
    """

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query cannot be empty.")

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

    # Highest relevance first.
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
    Select the strongest matching lines and their surrounding
    code, then merge overlapping ranges.

    This prevents common terms from flooding the AI context.
    """

    matching_lines = []

    for index, line in enumerate(lines):

        lower_line = line.lower()

        matched_terms = [
            term
            for term in terms
            if term in lower_line
        ]

        if matched_terms:

            matching_lines.append({
                "index": index,
                "score": len(matched_terms),
            })

    if not matching_lines:
        return []

    # Select the strongest matching lines first.
    ranked_lines = sorted(
        matching_lines,
        key=lambda item: item["score"],
        reverse=True
    )

    ranked_lines = ranked_lines[
        :MAX_MATCHING_LINES_PER_FILE
    ]

    # Restore source-code order.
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

        # Merge overlapping ranges.
        if ranges and start <= ranges[-1][1]:

            ranges[-1] = (
                ranges[-1][0],
                max(ranges[-1][1], end)
            )

        else:
            ranges.append((start, end))

    return ranges


# =========================================================
# PROJECT CONTEXT RETRIEVAL
# =========================================================

def get_project_context(
    query,
    project_name=None,
    max_files=3,
    context_lines=3,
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
                "code": "..."
            }
        ],
        "total_characters": 3000
    }

    Only reads authorized project files.
    Does not execute or modify source code.
    """

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query cannot be empty.")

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
        }

    results = search_project(
        query,
        project_name=project_name,
        max_results=max_files
    )

    context_sections = []
    total_chars = 0

    for result in results:

        if total_chars >= max_total_chars:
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

        sections = []

        for start, end in ranges:

            section = "\n".join(
                f"{line_number + 1}: {lines[line_number]}"
                for line_number in range(start, end)
            )

            sections.append(section)

        code = "\n\n...\n\n".join(sections)

        remaining = max_total_chars - total_chars

        if remaining <= 0:
            break

        # Limit how much one file can dominate the context.
        file_budget = min(
            MAX_CHARS_PER_FILE,
            remaining
        )

        code = code[:file_budget]

        if not code.strip():
            continue

        context_sections.append({
            "project": project,
            "file": result["file"],
            "relevance_score": result["score"],
            "matched_terms": result["matched_terms"],
            "code": code,
        })

        total_chars += len(code)

    return {
        "query": query,
        "files_found": len(context_sections),
        "context": context_sections,
        "total_characters": total_chars,
    }
