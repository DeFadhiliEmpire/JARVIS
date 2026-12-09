
import re
import platform
import subprocess
import ctypes
import pyautogui
from ctypes import wintypes
from datetime import datetime


# ============================================================
# 1. APPLICATION ALLOWLIST
# ============================================================

# Only explicitly registered applications can be launched.
# Never accept executable paths or shell commands from the AI.

APP_ALLOWLIST = {
    "notepad": {
        "executable": "notepad.exe",
        "aliases": ["notepad", "text editor"],
        "window_processes": ["notepad.exe"],
        "window_titles": ["notepad"],
    },

    "calculator": {
        "executable": "calc.exe",
        "aliases": ["calculator", "calc"],
        "window_processes": ["calculator.exe"],
        "window_titles": ["calculator"],
    },

    "paint": {
        "executable": "mspaint.exe",
        "aliases": ["paint", "ms paint", "microsoft paint"],
        "window_processes": ["mspaint.exe"],
        "window_titles": ["paint"],
    },

    "file explorer": {
        "executable": "explorer.exe",
        "aliases": [
            "file explorer",
            "explorer",
            "files",
            "file manager",
        ],
        "window_processes": ["explorer.exe"],
        "window_titles": [],
    },

    "command prompt": {
        "executable": "cmd.exe",
        "aliases": ["command prompt", "cmd", "terminal"],
        "window_processes": ["cmd.exe"],
        "window_titles": ["command prompt"],
    },
}


def normalize_app_name(name: str) -> str:
    return " ".join(name.lower().strip().split())


def resolve_application(app_name: str):
    """Resolve an application name against the allowlist."""

    requested_name = normalize_app_name(app_name)

    for canonical_name, config in APP_ALLOWLIST.items():
        accepted_names = [canonical_name] + config["aliases"]

        if requested_name in accepted_names:
            return canonical_name, config

    return None


# ============================================================
# 2. APPLICATION LAUNCHING
# ============================================================

def open_application(app_name: str) -> dict:
    """Launch an approved Windows application."""

    if platform.system() != "Windows":
        return {
            "success": False,
            "message": "Desktop control currently supports Windows only.",
        }

    if not isinstance(app_name, str) or not app_name.strip():
        return {
            "success": False,
            "message": "No application name was provided.",
        }

    approved_app = resolve_application(app_name)

    if approved_app is None:
        return {
            "success": False,
            "message": f"Application '{app_name}' is not approved for launch.",
        }

    canonical_name, config = approved_app

    try:
        process = subprocess.Popen(
            [config["executable"]],
            shell=False,
        )

        return {
            "success": True,
            "action": "open_application",
            "application": canonical_name,
            "process_id": process.pid,
            "message": f"{canonical_name.capitalize()} launched successfully.",
            "timestamp": datetime.now().isoformat(),
        }

    except FileNotFoundError:
        return {
            "success": False,
            "message": f"{canonical_name.capitalize()} could not be found.",
        }

    except OSError as error:
        return {
            "success": False,
            "message": f"Windows could not launch {canonical_name}: {error}",
        }


# ============================================================
# 3. WINDOWS API CONFIGURATION
# ============================================================

if platform.system() == "Windows":

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    SW_MINIMIZE = 6
    SW_MAXIMIZE = 3
    SW_RESTORE = 9

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

    EnumWindowsProc = ctypes.WINFUNCTYPE(
        wintypes.BOOL,
        wintypes.HWND,
        wintypes.LPARAM,
    )

    user32.EnumWindows.argtypes = [
        EnumWindowsProc,
        wintypes.LPARAM,
    ]
    user32.EnumWindows.restype = wintypes.BOOL

    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL

    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int

    user32.GetWindowTextW.argtypes = [
        wintypes.HWND,
        wintypes.LPWSTR,
        ctypes.c_int,
    ]
    user32.GetWindowTextW.restype = ctypes.c_int

    user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD

    user32.ShowWindow.argtypes = [
        wintypes.HWND,
        ctypes.c_int,
    ]
    user32.ShowWindow.restype = wintypes.BOOL

    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL

    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.restype = wintypes.BOOL

    kernel32.OpenProcess.argtypes = [
        wintypes.DWORD,
        wintypes.BOOL,
        wintypes.DWORD,
    ]
    kernel32.OpenProcess.restype = wintypes.HANDLE

    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL


# ============================================================
# 4. WINDOWS PROCESS AND TITLE INFORMATION
# ============================================================

def get_window_process_name(hwnd) -> str:
    """Get the executable name belonging to a window."""

    process_id = wintypes.DWORD()

    user32.GetWindowThreadProcessId(
        hwnd,
        ctypes.byref(process_id),
    )

    process_handle = kernel32.OpenProcess(
        PROCESS_QUERY_LIMITED_INFORMATION,
        False,
        process_id.value,
    )

    if not process_handle:
        return ""

    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buffer))

        success = kernel32.QueryFullProcessImageNameW(
            process_handle,
            0,
            buffer,
            ctypes.byref(size),
        )

        if success:
            return buffer.value.split("\\")[-1].lower()

        return ""

    finally:
        kernel32.CloseHandle(process_handle)


def get_window_title(hwnd) -> str:
    """Read a window's title."""

    length = user32.GetWindowTextLengthW(hwnd)

    if length <= 0:
        return ""

    buffer = ctypes.create_unicode_buffer(length + 1)

    user32.GetWindowTextW(
        hwnd,
        buffer,
        length + 1,
    )

    return buffer.value.strip()


# ============================================================
# 5. ENUMERATE OPEN WINDOWS
# ============================================================

def list_open_windows() -> dict:
    """Return visible top-level windows with readable titles."""

    if platform.system() != "Windows":
        return {
            "success": False,
            "message": "Window management currently supports Windows only.",
            "windows": [],
        }

    windows = []

    def callback(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True

        title = get_window_title(hwnd)

        if not title:
            return True

        process_id = wintypes.DWORD()

        user32.GetWindowThreadProcessId(
            hwnd,
            ctypes.byref(process_id),
        )

        windows.append({
            "title": title,
            "process": get_window_process_name(hwnd),
            "process_id": process_id.value,
            "handle": int(hwnd),
        })

        return True

    callback_reference = EnumWindowsProc(callback)

    user32.EnumWindows(
        callback_reference,
        0,
    )

    return {
        "success": True,
        "action": "list_windows",
        "count": len(windows),
        "windows": windows,
        "timestamp": datetime.now().isoformat(),
    }


# ============================================================
# 6. FIND A WINDOW BELONGING TO AN APPLICATION
# ============================================================

def find_application_windows(app_name: str) -> list:
    """Find visible windows belonging to an approved application."""

    approved_app = resolve_application(app_name)

    if approved_app is None:
        return []

    canonical_name, config = approved_app

    result = list_open_windows()

    if not result["success"]:
        return []

    matching_windows = []

    allowed_processes = config["window_processes"]
    allowed_titles = config["window_titles"]

    for window in result["windows"]:

        process_matches = (
            window["process"] in allowed_processes
        )

        normalized_title = normalize_app_name(window["title"])

        title_matches = any(
            keyword in normalized_title
            for keyword in allowed_titles
        )

        if process_matches or title_matches:
            matching_windows.append(window)

    return matching_windows


# ============================================================
# 7. WINDOW MANAGEMENT
# ============================================================

def manage_window(app_name: str, operation: str) -> dict:
    """
    Minimize, maximize, restore or focus an approved application window.

    Does not close windows or terminate processes.
    """

    if platform.system() != "Windows":
        return {
            "success": False,
            "message": "Window management currently supports Windows only.",
        }

    approved_app = resolve_application(app_name)

    if approved_app is None:
        return {
            "success": False,
            "message": f"Application '{app_name}' is not registered.",
        }

    canonical_name, _ = approved_app

    windows = find_application_windows(canonical_name)

    if not windows:
        return {
            "success": False,
            "application": canonical_name,
            "message": f"No open window was found for {canonical_name}.",
        }

    if len(windows) > 1:
        return {
            "success": False,
            "application": canonical_name,
            "message": (
                f"Multiple {canonical_name} windows were found. "
                "Please close or identify the window you want to control."
            ),
            "matching_windows": [
                window["title"] for window in windows
            ],
        }

    window = windows[0]
    hwnd = wintypes.HWND(window["handle"])

    if not user32.IsWindow(hwnd):
        return {
            "success": False,
            "message": "The selected window no longer exists.",
        }

    operations = {
        "minimize": (SW_MINIMIZE, "minimized"),
        "maximize": (SW_MAXIMIZE, "maximized"),
        "restore": (SW_RESTORE, "restored"),
    }

    if operation == "focus":
        user32.ShowWindow(hwnd, SW_RESTORE)

        focused = user32.SetForegroundWindow(hwnd)

        if not focused:
            return {
                "success": False,
                "application": canonical_name,
                "message": (
                    f"Windows did not allow JARVIS to focus "
                    f"{canonical_name}."
                ),
            }

        return {
            "success": True,
            "action": "focus_window",
            "application": canonical_name,
            "window_title": window["title"],
            "message": f"Switched to {canonical_name}.",
        }

    if operation not in operations:
        return {
            "success": False,
            "message": "Unsupported window operation.",
        }

    show_command, status = operations[operation]

    user32.ShowWindow(hwnd, show_command)

    return {
        "success": True,
        "action": f"{operation}_window",
        "application": canonical_name,
        "window_title": window["title"],
        "message": f"{canonical_name.capitalize()} {status} successfully.",
        "timestamp": datetime.now().isoformat(),
    }


# ============================================================
# 8. DESKTOP COMMAND RECOGNITION
# ============================================================

def recognize_desktop_command(message: str):
    """Recognize application-launch commands."""

    if not isinstance(message, str):
        return None

    text = message.lower().strip()
    text = re.sub(r"^hey\s+jarvis[\s,]*", "", text)

    patterns = [
        r"open\s+(.+)",
        r"launch\s+(.+)",
        r"start\s+(.+)",
        r"please\s+open\s+(.+)",
        r"please\s+launch\s+(.+)",
        r"please\s+start\s+(.+)",
        r"can you open\s+(.+)",
        r"could you open\s+(.+)",
    ]

    for pattern in patterns:
        match = re.fullmatch(pattern, text)

        if match:
            return match.group(1).strip()

    return None


def recognize_window_command(message: str):
    """Recognize supported window-management commands."""

    if not isinstance(message, str):
        return None

    text = message.lower().strip()
    text = re.sub(r"^hey\s+jarvis[\s,]*", "", text)
    text = re.sub(r"[.!?]+$", "", text).strip()

    # List currently open windows.
    list_patterns = [
        r"list open windows",
        r"show open windows",
        r"which windows are open",
        r"what windows are open",
        r"show me open windows",
    ]

    if any(re.fullmatch(pattern, text) for pattern in list_patterns):
        return {"operation": "list"}

    patterns = [
        (r"(?:please\s+)?minimize\s+(.+)", "minimize"),
        (r"(?:please\s+)?minimise\s+(.+)", "minimize"),
        (r"(?:please\s+)?maximize\s+(.+)", "maximize"),
        (r"(?:please\s+)?maximise\s+(.+)", "maximize"),
        (r"(?:please\s+)?restore\s+(.+)", "restore"),
        (r"(?:please\s+)?switch\s+to\s+(.+)", "focus"),
        (r"(?:please\s+)?focus\s+on\s+(.+)", "focus"),
        (r"(?:please\s+)?activate\s+(.+)", "focus"),
        (r"(?:please\s+)?bring\s+(.+)\s+to\s+front", "focus"),
    ]

    for pattern, operation in patterns:
        match = re.fullmatch(pattern, text)

        if match:
            return {
                "operation": operation,
                "application": match.group(1).strip(),
            }

    return None


# ============================================================
# 9. MAIN DESKTOP COMMAND HANDLER
# ============================================================

def handle_desktop_command(message: str):
    """
    Route recognized desktop commands to approved Python functions.

    Returns None for ordinary conversations.
    """

    if not isinstance(message, str):
        return None

    # First: window-management commands.
    window_command = recognize_window_command(message)

    if window_command is not None:

        if window_command["operation"] == "list":
            result = list_open_windows()

        else:
            result = manage_window(
                app_name=window_command["application"],
                operation=window_command["operation"],
            )

        return {
            "success": result["success"],
            "action": result.get("action", "window_management"),
            "application": result.get("application"),
            "message": result.get(
                "message",
                "Window operation completed.",
            ),
            "details": result,
        }

    # Second: application-launch commands.
    application_name = recognize_desktop_command(message)

    if application_name is None:
        return None

    result = open_application(application_name)

    return {
        "success": result["success"],
        "action": "open_application",
        "application": application_name,
        "message": result["message"],
        "details": result,
    }
