
import os
import winreg
from pathlib import Path


MAX_LISTING_ITEMS = 100
MAX_SEARCH_RESULTS = 50
MAX_SEARCH_DEPTH = 10
MAX_SCANNED_DIRECTORIES = 2000

EXCLUDED_SEARCH_DIRECTORIES = {
    "venv",
    ".venv",
    "node_modules",
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".next",
    ".nuxt",
    ".cache",
    "dist",
    "build",
    "coverage",
    ".idea",
}


REGISTRY_PATH = (
    r"Software\Microsoft\Windows\CurrentVersion"
    r"\Explorer\User Shell Folders"
)

ALLOWED_FOLDERS = {
    "desktop": "Desktop",
    "documents": "Personal",
    "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
}


def get_allowed_directories() -> dict:
    """
    Get approved Windows directories from the registry.

    Supports redirected folders, including OneDrive.
    """

    directories = {}

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            REGISTRY_PATH,
        ) as key:

            for folder_name, registry_name in ALLOWED_FOLDERS.items():
                try:
                    raw_path, _ = winreg.QueryValueEx(
                        key,
                        registry_name,
                    )

                    expanded_path = os.path.expandvars(raw_path)
                    resolved_path = Path(expanded_path).resolve()

                    if resolved_path.exists() and resolved_path.is_dir():
                        directories[folder_name] = resolved_path

                except (OSError, ValueError, RuntimeError):
                    continue

    except OSError:
        pass

    return directories


def resolve_allowed_path(
    folder_name: str,
    relative_path: str = "",
) -> tuple:
    """
    Resolve a directory inside Desktop, Documents, or Downloads.

    Rejects:
        - Unapproved root directories.
        - Absolute paths.
        - Parent-directory traversal.
        - Paths that resolve outside the approved root.
        - Files instead of directories.
    """

    if not isinstance(folder_name, str):
        return None, "Invalid folder name."

    folder_name = folder_name.lower().strip()

    allowed_directories = get_allowed_directories()
    root = allowed_directories.get(folder_name)

    if root is None:
        return (
            None,
            f"Access denied. '{folder_name}' is not an approved "
            "location or could not be found.",
        )

    if not isinstance(relative_path, str):
        return None, "Invalid relative path."

    relative_path = relative_path.strip()

    if "\x00" in relative_path:
        return None, "Invalid path."

    if relative_path:
        requested_path = Path(relative_path)

        if requested_path.is_absolute() or requested_path.drive:
            return None, "Absolute paths are not permitted."

        if ".." in requested_path.parts:
            return None, "Parent-directory traversal is not permitted."

    else:
        requested_path = Path(".")

    try:
        # Resolve both paths to their canonical locations.
        root = root.resolve()
        resolved_path = (root / requested_path).resolve(strict=False)

        # Ensure the requested path remains inside the approved root.
        if not resolved_path.is_relative_to(root):
            return (
                None,
                "Access denied. Path is outside the approved directory.",
            )

        if not resolved_path.exists():
            return None, "The requested path does not exist."

        if not resolved_path.is_dir():
            return None, "The requested path is not a directory."

        return resolved_path, None

    except (OSError, ValueError, RuntimeError):
        return None, "Unable to resolve the requested path."


def open_directory(
    folder_name: str,
    relative_path: str = "",
) -> dict:
    """
    Open an approved directory in Windows File Explorer.

    Only opens directories inside:
        Desktop
        Documents
        Downloads

    Never executes files.
    """

    directory, error = resolve_allowed_path(
        folder_name,
        relative_path,
    )

    if error:
        return {
            "success": False,
            "action": "open_directory",
            "message": error,
        }

    try:
        # Windows opens the directory in File Explorer.
        os.startfile(str(directory))

        folder_label = folder_name.lower()

        if relative_path:
            folder_label += f"/{relative_path}"

        return {
            "success": True,
            "action": "open_directory",
            "folder": folder_name,
            "directory": str(directory),
            "message": f"Opened {folder_label} in File Explorer.",
        }

    except OSError:
        return {
            "success": False,
            "action": "open_directory",
            "message": "Unable to open the requested directory.",
        }



def open_file(folder_name, relative_path):
    """
    Open a file inside an approved directory using
    its default Windows application.
    """

    import os
    from pathlib import Path

    try:
        if not isinstance(relative_path, str) or not relative_path.strip():
            return {
                "success": False,
                "action": "open_file",
                "message": "Please specify a file to open."
            }

        requested_path = Path(relative_path)

        # Reject absolute paths and parent-directory traversal.
        if requested_path.is_absolute() or requested_path.drive:
            return {
                "success": False,
                "action": "open_file",
                "message": "Absolute paths are not permitted."
            }

        if ".." in requested_path.parts:
            return {
                "success": False,
                "action": "open_file",
                "message": "Parent-directory traversal is not permitted."
            }

        if not requested_path.name or requested_path.name in (".", ".."):
            return {
                "success": False,
                "action": "open_file",
                "message": "Invalid file path."
            }

        # Resolve the parent directory using the existing
        # approved-directory validation.
        parent_relative_path = (
            ""
            if str(requested_path.parent) == "."
            else str(requested_path.parent)
        )

        directory, error = resolve_allowed_path(
            folder_name,
            parent_relative_path
        )

        if error:
            return {
                "success": False,
                "action": "open_file",
                "message": error
            }

        file_path = directory / requested_path.name

        # Reject symbolic links.
        if file_path.is_symlink():
            return {
                "success": False,
                "action": "open_file",
                "message": "Symbolic links are not allowed."
            }

        # Check that the requested file exists.
        if not file_path.exists():
            return {
                "success": False,
                "action": "open_file",
                "message": "The requested file does not exist."
            }

        # Reject directories.
        if not file_path.is_file():
            return {
                "success": False,
                "action": "open_file",
                "message": "The requested path is not a file."
            }

        # Open through Windows default application.
        os.startfile(str(file_path))

        return {
            "success": True,
            "action": "open_file",
            "folder": folder_name,
            "file": file_path.name,
            "path": str(file_path),
            "message": f"Opened {file_path.name} successfully."
        }

    except (ValueError, PermissionError) as error:
        return {
            "success": False,
            "action": "open_file",
            "message": str(error)
        }

    except FileNotFoundError:
        return {
            "success": False,
            "action": "open_file",
            "message": "The requested file does not exist."
        }

    except OSError as error:
        return {
            "success": False,
            "action": "open_file",
            "message": f"Could not open the file: {error}"
        }



def create_file(
    folder_name: str,
    relative_path: str,
    content: str = "",
) -> dict:
    """
    Create a new UTF-8 text file inside an approved directory.

    Existing files are never overwritten.
    """

    if not isinstance(relative_path, str) or not relative_path.strip():
        return {
            "success": False,
            "action": "create_file",
            "message": "A valid file path is required.",
        }

    if not isinstance(content, str):
        return {
            "success": False,
            "action": "create_file",
            "message": "File content must be text.",
        }

    if len(content.encode("utf-8")) > 1_000_000:
        return {
            "success": False,
            "action": "create_file",
            "message": "File content exceeds the 1 MB limit.",
        }

    try:
        requested_path = Path(relative_path)

        # Reject absolute paths and drive-based paths.
        if requested_path.is_absolute() or requested_path.drive:
            return {
                "success": False,
                "action": "create_file",
                "message": "Absolute paths are not allowed.",
            }

        # Reject traversal and invalid path components.
        if (
            "\x00" in relative_path
            or ".." in requested_path.parts
            or not requested_path.name
            or requested_path.name in {".", ".."}
        ):
            return {
                "success": False,
                "action": "create_file",
                "message": "Invalid file path.",
            }

        filename = requested_path.name

        # Windows does not permit these characters in filenames.
        invalid_characters = '<>:"/\\|?*'

        if any(char in filename for char in invalid_characters):
            return {
                "success": False,
                "action": "create_file",
                "message": "The filename contains invalid characters.",
            }

        # Resolve and validate the parent directory.
        parent_relative_path = str(requested_path.parent)

        if parent_relative_path == ".":
            parent_relative_path = ""

        parent_directory, error = resolve_allowed_path(
            folder_name,
            parent_relative_path,
        )

        if error:
            return {
                "success": False,
                "action": "create_file",
                "message": error,
            }

        # Construct the final path only after validating the parent.
        target_path = parent_directory / filename

        # Reject an existing file, directory, or symbolic link.
        if target_path.exists() or target_path.is_symlink():
            return {
                "success": False,
                "action": "create_file",
                "message": "An item with that name already exists.",
            }

        # Exclusive creation ("x") prevents overwriting existing files.
        with target_path.open(
            mode="x",
            encoding="utf-8",
            newline="",
        ) as file:
            file.write(content)

        return {
            "success": True,
            "action": "create_file",
            "folder": folder_name,
            "file_name": filename,
            "relative_path": relative_path,
            "full_path": str(target_path),
            "size_bytes": target_path.stat().st_size,
            "message": f"Successfully created {filename}.",
        }

    except FileExistsError:
        return {
            "success": False,
            "action": "create_file",
            "message": "An item with that name already exists.",
        }

    except PermissionError:
        return {
            "success": False,
            "action": "create_file",
            "message": "Permission denied while creating the file.",
        }

    except OSError as error:
        return {
            "success": False,
            "action": "create_file",
            "message": f"Could not create the file: {error}",
        }



def list_directory(
    folder_name: str,
    relative_path: str = "",
    item_type: str = "all",
) -> dict:
    """
    List files and folders in an approved directory.

    item_type:
        all     - List files and folders.
        files   - List files only.
        folders - List folders only.
    """

    if item_type not in ("all", "files", "folders"):
        return {
            "success": False,
            "action": "list_directory",
            "message": "Unsupported directory item type.",
        }

    directory, error = resolve_allowed_path(
        folder_name,
        relative_path,
    )

    if error:
        return {
            "success": False,
            "action": "list_directory",
            "message": error,
        }

    entries = []

    try:
        with os.scandir(directory) as scanner:

            for entry in scanner:

                try:
                    # Never follow symbolic links.
                    if entry.is_symlink():
                        continue

                    is_folder = entry.is_dir(
                        follow_symlinks=False
                    )

                    is_file = entry.is_file(
                        follow_symlinks=False
                    )

                    if item_type == "folders" and not is_folder:
                        continue

                    if item_type == "files" and not is_file:
                        continue

                    if is_folder:
                        entries.append({
                            "name": entry.name,
                            "type": "folder",
                        })

                    elif is_file:
                        entries.append({
                            "name": entry.name,
                            "type": "file",
                            "extension": Path(entry.name).suffix.lower(),
                            "size_bytes": entry.stat(
                                follow_symlinks=False
                            ).st_size,
                        })

                    else:
                        continue

                except OSError:
                    continue

                if len(entries) >= MAX_LISTING_ITEMS:
                    break

    except PermissionError:
        return {
            "success": False,
            "action": "list_directory",
            "message": "Permission denied when accessing this directory.",
        }

    except OSError:
        return {
            "success": False,
            "action": "list_directory",
            "message": "Unable to read this directory.",
        }

    # Folders first, followed by files, alphabetically.
    entries.sort(
        key=lambda item: (
            item["type"] != "folder",
            item["name"].casefold(),
        )
    )

    folder_count = sum(
        1 for item in entries
        if item["type"] == "folder"
    )

    file_count = sum(
        1 for item in entries
        if item["type"] == "file"
    )

    total_items = len(entries)

    try:
        actual_count = 0

        with os.scandir(directory) as scanner:
            for entry in scanner:

                try:
                    if entry.is_symlink():
                        continue

                    is_folder = entry.is_dir(
                        follow_symlinks=False
                    )

                    is_file = entry.is_file(
                        follow_symlinks=False
                    )

                    if item_type == "folders" and not is_folder:
                        continue

                    if item_type == "files" and not is_file:
                        continue

                    if is_folder or is_file:
                        actual_count += 1

                except OSError:
                    continue

        truncated = actual_count > MAX_LISTING_ITEMS

    except OSError:
        truncated = False

    folder_label = folder_name.lower()

    if relative_path:
        folder_label += f"/{relative_path}"

    if item_type == "folders":
        message = f"Found {folder_count} folders in {folder_label}."

    elif item_type == "files":
        message = f"Found {file_count} files in {folder_label}."

    else:
        message = (
            f"Found {folder_count} folders and "
            f"{file_count} files in {folder_label}."
        )

    if truncated:
        message += (
            f" Showing the first {MAX_LISTING_ITEMS} matching items."
        )

    return {
        "success": True,
        "action": "list_directory",
        "folder": folder_name,
        "directory": str(directory),
        "total_items": total_items,
        "folder_count": folder_count,
        "file_count": file_count,
        "truncated": truncated,
        "items": entries,
        "message": message,
    }



def search_directory(
    folder_name: str,
    query: str = "",
    relative_path: str = "",
    extension: str = None,
    item_type: str = "all",
    max_results: int = MAX_SEARCH_RESULTS,
) -> dict:
    """
    Recursively search an approved directory by name.

    query:
        Partial or complete filename/folder name.
        Case-insensitive.

    extension:
        Optional file extension, e.g. ".pdf" or "pdf".

    item_type:
        all     - Search files and folders.
        files   - Search files only.
        folders - Search folders only.

    Searches only inside approved directories.
    Never follows symbolic links or Windows junctions.
    """

    if not isinstance(query, str):
        return {
            "success": False,
            "action": "search_directory",
            "message": "Invalid search query.",
        }

    if not isinstance(relative_path, str):
        return {
            "success": False,
            "action": "search_directory",
            "message": "Invalid relative directory path.",
        }

    if item_type not in ("all", "files", "folders"):
        return {
            "success": False,
            "action": "search_directory",
            "message": "Unsupported search item type.",
        }

    if not isinstance(max_results, int) or isinstance(max_results, bool):
        return {
            "success": False,
            "action": "search_directory",
            "message": "Invalid result limit.",
        }

    if not 1 <= max_results <= MAX_SEARCH_RESULTS:
        return {
            "success": False,
            "action": "search_directory",
            "message": f"Result limit must be between 1 and {MAX_SEARCH_RESULTS}.",
        }

    query = query.strip().casefold()

    if extension is not None:
        if not isinstance(extension, str) or not extension.strip():
            return {
                "success": False,
                "action": "search_directory",
                "message": "Invalid file extension.",
            }

        extension = extension.strip().casefold()

        if not extension.startswith("."):
            extension = "." + extension

        if extension in (".", "..") or "/" in extension or "\\" in extension:
            return {
                "success": False,
                "action": "search_directory",
                "message": "Invalid file extension.",
            }

        if item_type == "folders":
            return {
                "success": False,
                "action": "search_directory",
                "message": "File extensions cannot be used when searching folders only.",
            }

    if not query and not extension:
        return {
            "success": False,
            "action": "search_directory",
            "message": "Please provide a search name or file extension.",
        }

    # Resolve and validate the approved starting directory.
    root, error = resolve_allowed_path(
        folder_name,
        relative_path,
    )

    if error:
        return {
            "success": False,
            "action": "search_directory",
            "message": error,
        }

    results = []

    scanned_directories = 0
    skipped_directories = 0
    depth_limited = False
    scan_limited = False
    results_limited = False

    # Each entry contains (directory path, current depth).
    pending_directories = [(root, 0)]

    # Detect Windows junctions where supported.
    is_junction = getattr(os.path, "isjunction", None)

    try:
        while pending_directories:

            if scanned_directories >= MAX_SCANNED_DIRECTORIES:
                scan_limited = True
                break

            current_directory, depth = pending_directories.pop()

            scanned_directories += 1

            try:
                with os.scandir(current_directory) as scanner:

                    for entry in scanner:

                        try:
                            # Never follow symbolic links.
                            if entry.is_symlink():
                                continue

                            # Avoid following Windows junctions.
                            if is_junction and is_junction(entry.path):
                                continue

                            is_folder = entry.is_dir(
                                follow_symlinks=False
                            )

                            is_file = entry.is_file(
                                follow_symlinks=False
                            )

                            if not is_folder and not is_file:
                                continue

                            if item_type == "files" and not is_file:
                                continue

                            if item_type == "folders" and not is_folder:
                                continue

                            # Match the name, not file contents.
                            name_matches = (
                                not query
                                or query in entry.name.casefold()
                            )

                            extension_matches = (
                                extension is None
                                or (
                                    is_file
                                    and Path(entry.name).suffix.casefold()
                                    == extension
                                )
                            )

                            if name_matches and extension_matches:

                                entry_path = Path(entry.path)

                                result = {
                                    "name": entry.name,
                                    "type": (
                                        "folder" if is_folder else "file"
                                    ),
                                    "relative_path": (
                                        entry_path.relative_to(root).as_posix()
                                    ),
                                }

                                if is_file:
                                    result["extension"] = (
                                        Path(entry.name).suffix.lower()
                                    )

                                    result["size_bytes"] = entry.stat(
                                        follow_symlinks=False
                                    ).st_size

                                results.append(result)

                                if len(results) >= max_results:
                                    results_limited = True
                                    break

                            # Schedule subdirectories for recursive search.
                            if is_folder:

                                # Skip common generated and dependency folders.
                                if is_folder and entry.name.casefold() in EXCLUDED_SEARCH_DIRECTORIES:
                                    continue

                                if depth < MAX_SEARCH_DEPTH:
                                    pending_directories.append(
                                        (Path(entry.path), depth + 1)
                                    )
                                else:
                                    depth_limited = True

                        except OSError:
                            continue

                if results_limited:
                    break

            except (PermissionError, OSError):
                skipped_directories += 1
                continue

    except (OSError, ValueError, RuntimeError):
        return {
            "success": False,
            "action": "search_directory",
            "message": "An error occurred while searching the directory.",
        }

    # Sort results alphabetically.
    results.sort(
        key=lambda item: (
            item["type"] != "folder",
            item["name"].casefold(),
        )
    )

    folder_label = folder_name.lower()

    if relative_path:
        folder_label += f"/{relative_path}"

    if extension:
        description = f"files with extension {extension}"
    elif query:
        description = f"items matching '{query}'"
    else:
        description = "matching items"

    message = (
        f"Found {len(results)} {description} "
        f"in {folder_label}."
    )

    if results_limited:
        message += f" Showing the first {max_results} results."

    if scan_limited:
        message += " Search stopped after reaching the directory scan limit."

    if depth_limited:
        message += f" Some folders exceeded the maximum search depth of {MAX_SEARCH_DEPTH}."

    if skipped_directories:
        message += (
            f" Could not access {skipped_directories} directories."
        )

    search_incomplete = (
        results_limited or scan_limited or depth_limited or skipped_directories > 0
    )

    if not results and search_incomplete:
        message += (
            " No matches were found in the scanned directories. "
            "Additional matches may exist because the search "
            "did not complete."
        )
    elif not results:
        message += " No matching items were found."   

    return {
        "success": True,
        "action": "search_directory",
        "folder": folder_name.lower(),
        "starting_directory": str(root),
        "query": query,
        "extension": extension,
        "item_type": item_type,
        "result_count": len(results),
        "scanned_directories": scanned_directories,
        "skipped_directories": skipped_directories,
       "truncated": search_incomplete,
        "items": results,
        "message": message,
    }
