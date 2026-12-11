
import os
import platform
import winreg

from pathlib import Path


# Windows Known Folder registry locations.
USER_SHELL_FOLDERS = (
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
)

FOLDER_REGISTRY_NAMES = {
    "desktop": "Desktop",
    "documents": "Personal",
    "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
}

MAX_LISTING_ITEMS = 100


def get_allowed_directories() -> dict:
    """
    Discover the actual Windows Desktop, Documents and Downloads paths.

    Registry values support OneDrive and other folder redirections.
    """

    if platform.system() != "Windows":
        return {}

    directories = {}

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            USER_SHELL_FOLDERS,
            0,
            winreg.KEY_READ,
        ) as registry_key:

            for folder_name, registry_name in (
                FOLDER_REGISTRY_NAMES.items()
            ):
                try:
                    value, _ = winreg.QueryValueEx(
                        registry_key,
                        registry_name,
                    )

                    path = Path(
                        os.path.expandvars(value)
                    ).expanduser().resolve()

                    if path.is_dir():
                        directories[folder_name] = path

                except OSError:
                    continue

    except OSError:
        return {}

    return directories


def resolve_allowed_path(
    folder_name: str,
    relative_path: str = "",
):
    """
    Resolve a path while enforcing the approved directory boundary.

    Rejects:
    - Unknown folder names.
    - Absolute paths.
    - Parent-directory traversal.
    - Symbolic links that resolve outside the approved directory.
    """

    if not isinstance(folder_name, str):
        return None, "Invalid folder name."

    folder_name = folder_name.lower().strip()

    directories = get_allowed_directories()

    root = directories.get(folder_name)

    if root is None:
        return None, (
            f"Access denied. '{folder_name}' is not an approved "
            "location or could not be found."
        )

    if not isinstance(relative_path, str):
        return None, "Invalid relative path."

    relative_path = relative_path.strip()

    if relative_path:
        candidate_part = Path(relative_path)

        if candidate_part.is_absolute():
            return None, "Absolute paths are not permitted."

        if ".." in candidate_part.parts:
            return None, "Parent-directory traversal is not permitted."

        candidate = root / candidate_part

    else:
        candidate = root

    try:
        resolved = candidate.resolve(strict=False)

        # Ensure the resolved target remains inside the approved root.
        resolved.relative_to(root)

    except (OSError, ValueError, RuntimeError):
        return None, "Access denied. Path is outside approved locations."

    return resolved, None


def list_directory(
    folder_name: str,
    relative_path: str = "",
) -> dict:
    """
    List immediate files and folders in an approved location.

    Does not recursively traverse directories.
    Does not follow symbolic links.
    """

    target, error = resolve_allowed_path(
        folder_name,
        relative_path,
    )

    if error:
        return {
            "success": False,
            "action": "list_directory",
            "message": error,
        }

    if not target.exists():
        return {
            "success": False,
            "action": "list_directory",
            "message": "The requested directory does not exist.",
        }

    if not target.is_dir():
        return {
            "success": False,
            "action": "list_directory",
            "message": "The requested path is not a directory.",
        }

    try:
        entries = []

        with os.scandir(target) as iterator:
            for entry in iterator:

                # Do not follow symbolic links.
                if entry.is_symlink():
                    continue

                try:
                    if entry.is_dir(follow_symlinks=False):
                        entries.append({
                            "name": entry.name,
                            "type": "folder",
                        })

                    elif entry.is_file(follow_symlinks=False):
                        entries.append({
                            "name": entry.name,
                            "type": "file",
                            "extension": Path(
                                entry.name
                            ).suffix.lower(),
                            "size_bytes": entry.stat(
                                follow_symlinks=False
                            ).st_size,
                        })

                except OSError:
                    continue

                if len(entries) >= MAX_LISTING_ITEMS:
                    break

        entries.sort(
            key=lambda item: (
                item["type"] != "folder",
                item["name"].lower(),
            )
        )

        folder_count = sum(
            item["type"] == "folder"
            for item in entries
        )

        file_count = sum(
            item["type"] == "file"
            for item in entries
        )

        return {
            "success": True,
            "action": "list_directory",
            "folder": folder_name,
            "directory": str(target),
            "total_items": len(entries),
            "folder_count": folder_count,
            "file_count": file_count,
            "truncated": len(entries) >= MAX_LISTING_ITEMS,
            "items": entries,
            "message": (
                f"Found {folder_count} folders and "
                f"{file_count} files in {folder_name}."
            ),
        }

    except PermissionError:
        return {
            "success": False,
            "action": "list_directory",
            "message": "Windows denied access to this directory.",
        }

    except OSError as error:
        return {
            "success": False,
            "action": "list_directory",
            "message": f"Directory listing failed: {error}",
        }
