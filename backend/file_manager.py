
import os
import winreg
from pathlib import Path


MAX_LISTING_ITEMS = 100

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
