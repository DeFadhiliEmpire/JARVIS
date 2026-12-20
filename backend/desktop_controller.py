
import re
import platform
import subprocess
import ctypes
import pyautogui
import time
from ctypes import wintypes
from datetime import datetime
from file_manager import (
    list_directory,
    open_directory,
    open_file,
    search_directory,
    create_file,
    resolve_allowed_path,
)
from database import (
    set_navigation_state,
    get_navigation_state,
    clear_navigation_state,
)

# Keep PyAutoGUI's emergency failsafe enabled.
# Move the mouse to the top-left corner to abort automation.
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.1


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
        # Configure Windows API function signatures.
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        user32.GetForegroundWindow.restype = wintypes.HWND

        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND,
            ctypes.POINTER(wintypes.DWORD),
        ]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD

        kernel32.GetCurrentThreadId.restype = wintypes.DWORD

        user32.AttachThreadInput.argtypes = [
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.BOOL,
        ]
        user32.AttachThreadInput.restype = wintypes.BOOL

        user32.BringWindowToTop.argtypes = [wintypes.HWND]
        user32.BringWindowToTop.restype = wintypes.BOOL

        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL

        # Identify the target, foreground and current threads.
        foreground_hwnd = user32.GetForegroundWindow()

        target_thread = user32.GetWindowThreadProcessId(
            hwnd, None
        )

        foreground_thread = (
            user32.GetWindowThreadProcessId(
                foreground_hwnd, None
            )
            if foreground_hwnd
            else 0
        )

        current_thread = kernel32.GetCurrentThreadId()

        attached_threads = []

        try:
            # Temporarily attach input queues where necessary.
            for thread_id in {
                foreground_thread,
                target_thread,
            }:
                if (
                    thread_id
                    and thread_id != current_thread
                    and thread_id not in attached_threads
                ):
                    attached = user32.AttachThreadInput(
                        current_thread,
                        thread_id,
                        True,
                    )

                    if attached:
                        attached_threads.append(thread_id)

            # Restore and bring the target window forward.
            user32.ShowWindow(hwnd, SW_RESTORE)

            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)

            # Give Windows time to process the focus change.
            time.sleep(0.15)

            # Verify actual foreground ownership.
            actual_foreground = user32.GetForegroundWindow()

            # Normalize both HWND values before comparison.
            target_handle = hwnd.value if hasattr(hwnd, "value") else int(hwnd)

            foreground_handle = (
                 actual_foreground.value
                 if hasattr(actual_foreground, "value")
                 else int(actual_foreground or 0)
            )

            if foreground_handle != target_handle:
                return {
                    "success": False,
                    "application": canonical_name,
                    "message": (
                        f"Windows could not activate "
                        f"{canonical_name}. The intended window "
                        f"did not become the foreground window."
                    ),
                }

            return {
                "success": True,
                "action": "focus_window",
                "application": canonical_name,
                "window_title": window["title"],
                "message": f"Switched to {canonical_name}.",
            }

        except Exception as error:
            return {
                "success": False,
                "application": canonical_name,
                "message": f"Window focus failed: {error}",
            }

        finally:
            # Always detach input queues, even after failure.
            for thread_id in reversed(attached_threads):
                user32.AttachThreadInput(
                    current_thread,
                    thread_id,
                    False,
                )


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
# KEYBOARD AND MOUSE AUTOMATION
# ============================================================

MAX_TYPED_CHARACTERS = 1000
MAX_SCROLL_CLICKS = 20

# Only explicitly approved individual keys.
ALLOWED_KEYS = {
    "enter": "enter",
    "return": "enter",
    "tab": "tab",
    "escape": "esc",
    "esc": "esc",
    "space": "space",
    "backspace": "backspace",
    "delete": "delete",
    "up": "up",
    "down": "down",
    "left": "left",
    "right": "right",
    "home": "home",
    "end": "end",
    "page up": "pageup",
    "page down": "pagedown",
}

# Explicitly approved shortcuts.
ALLOWED_SHORTCUTS = {
    "ctrl s": ("ctrl", "s"),
    "control s": ("ctrl", "s"),
    "ctrl+a": ("ctrl", "a"),
    "ctrl a": ("ctrl", "a"),
    "ctrl+c": ("ctrl", "c"),
    "ctrl c": ("ctrl", "c"),
    "ctrl+v": ("ctrl", "v"),
    "ctrl v": ("ctrl", "v"),
    "ctrl+z": ("ctrl", "z"),
    "ctrl z": ("ctrl", "z"),
    "ctrl+y": ("ctrl", "y"),
    "ctrl y": ("ctrl", "y"),
    "ctrl+f": ("ctrl", "f"),
    "ctrl f": ("ctrl", "f"),
    "ctrl+p": ("ctrl", "p"),
    "ctrl p": ("ctrl", "p"),
}


def type_text_in_application(text: str, app_name: str) -> dict:
    """Type text into an already-open approved application."""

    if platform.system() != "Windows":
        return {
            "success": False,
            "message": "Keyboard automation supports Windows only.",
        }

    if not isinstance(text, str) or not text.strip():
        return {
            "success": False,
            "message": "No text was provided.",
        }

    if len(text) > MAX_TYPED_CHARACTERS:
        return {
            "success": False,
            "message": f"Text exceeds the {MAX_TYPED_CHARACTERS}-character limit.",
        }

    # pyautogui.write uses keyboard-layout characters.
    # Reject unsupported Unicode instead of silently corrupting text.
    if not text.isascii():
        return {
            "success": False,
            "message": (
                "This initial typing implementation supports ASCII text only."
            ),
        }

    approved_app = resolve_application(app_name)

    if approved_app is None:
        return {
            "success": False,
            "message": f"Application '{app_name}' is not approved.",
        }

    canonical_name, _ = approved_app

    focus_result = manage_window(canonical_name, "focus")

    if not focus_result["success"]:
        return {
            "success": False,
            "message": focus_result["message"],
        }

    try:
        pyautogui.write(text, interval=0.02)

        return {
            "success": True,
            "action": "type_text",
            "application": canonical_name,
            "characters": len(text),
            "message": f"Typed text into {canonical_name}.",
            "timestamp": datetime.now().isoformat(),
        }

    except pyautogui.FailSafeException:
        return {
            "success": False,
            "message": "Automation stopped by the PyAutoGUI failsafe.",
        }

    except Exception as error:
        return {
            "success": False,
            "message": f"Keyboard typing failed: {error}",
        }


def press_key_in_application(key: str, app_name: str) -> dict:
    """Press an approved key or keyboard shortcut in an approved app."""

    if platform.system() != "Windows":
        return {
            "success": False,
            "message": "Keyboard automation supports Windows only.",
        }

    if not isinstance(key, str) or not key.strip():
        return {
            "success": False,
            "message": "No key was provided.",
        }

    approved_app = resolve_application(app_name)

    if approved_app is None:
        return {
            "success": False,
            "message": f"Application '{app_name}' is not approved.",
        }

    normalized_key = key.lower().strip()
    normalized_key = re.sub(r"\s+", " ", normalized_key)

    shortcut = ALLOWED_SHORTCUTS.get(normalized_key)
    single_key = ALLOWED_KEYS.get(normalized_key)

    if shortcut is None and single_key is None:
        return {
            "success": False,
            "message": f"Key or shortcut '{key}' is not approved.",
        }

    canonical_name, _ = approved_app

    focus_result = manage_window(canonical_name, "focus")

    if not focus_result["success"]:
        return {
            "success": False,
            "message": focus_result["message"],
        }

    try:
        if shortcut:
            pyautogui.hotkey(*shortcut)
        else:
            pyautogui.press(single_key)

        return {
            "success": True,
            "action": "press_key",
            "application": canonical_name,
            "key": normalized_key,
            "message": f"Pressed {normalized_key} in {canonical_name}.",
        }

    except pyautogui.FailSafeException:
        return {
            "success": False,
            "message": "Automation stopped by the PyAutoGUI failsafe.",
        }

    except Exception as error:
        return {
            "success": False,
            "message": f"Key press failed: {error}",
        }


def validate_mouse_coordinates(x: int, y: int) -> bool:
    """Ensure coordinates are within the actual screen boundaries."""

    width, height = pyautogui.size()

    return (
        isinstance(x, int)
        and isinstance(y, int)
        and 0 <= x < width
        and 0 <= y < height
    )


def move_mouse(x: int, y: int) -> dict:
    """Move the mouse to an approved screen coordinate."""

    if not validate_mouse_coordinates(x, y):
        return {
            "success": False,
            "message": "Mouse coordinates are outside the screen boundaries.",
        }

    try:
        pyautogui.moveTo(x, y, duration=0.2)

        return {
            "success": True,
            "action": "move_mouse",
            "x": x,
            "y": y,
            "message": f"Mouse moved to {x}, {y}.",
        }

    except pyautogui.FailSafeException:
        return {
            "success": False,
            "message": "Automation stopped by the PyAutoGUI failsafe.",
        }

    except Exception as error:
        return {
            "success": False,
            "message": f"Mouse movement failed: {error}",
        }


def click_mouse(x: int, y: int, button: str = "left",
                clicks: int = 1) -> dict:
    """Click at a screen coordinate."""

    if not validate_mouse_coordinates(x, y):
        return {
            "success": False,
            "message": "Mouse coordinates are outside the screen boundaries.",
        }

    if button not in ("left", "right"):
        return {
            "success": False,
            "message": "Only left and right mouse clicks are supported.",
        }

    if clicks not in (1, 2):
        return {
            "success": False,
            "message": "Only single and double clicks are supported.",
        }

    try:
        pyautogui.click(
            x=x,
            y=y,
            clicks=clicks,
            interval=0.15,
            button=button,
        )

        return {
            "success": True,
            "action": "click_mouse",
            "x": x,
            "y": y,
            "button": button,
            "clicks": clicks,
            "message": f"{button.capitalize()} click completed at {x}, {y}.",
        }

    except pyautogui.FailSafeException:
        return {
            "success": False,
            "message": "Automation stopped by the PyAutoGUI failsafe.",
        }

    except Exception as error:
        return {
            "success": False,
            "message": f"Mouse click failed: {error}",
        }


def scroll_mouse(direction: str, clicks: int = 3) -> dict:
    """Scroll the mouse wheel up or down."""

    if direction not in ("up", "down"):
        return {
            "success": False,
            "message": "Scroll direction must be up or down.",
        }

    if not isinstance(clicks, int) or not 1 <= clicks <= MAX_SCROLL_CLICKS:
        return {
            "success": False,
            "message": f"Scroll amount must be between 1 and {MAX_SCROLL_CLICKS}.",
        }

    try:
        amount = clicks if direction == "up" else -clicks

        pyautogui.scroll(amount)

        return {
            "success": True,
            "action": "scroll_mouse",
            "direction": direction,
            "clicks": clicks,
            "message": f"Scrolled {direction} {clicks} times.",
        }

    except pyautogui.FailSafeException:
        return {
            "success": False,
            "message": "Automation stopped by the PyAutoGUI failsafe.",
        }

    except Exception as error:
        return {
            "success": False,
            "message": f"Mouse scrolling failed: {error}",
        }



def recognize_input_command(message: str):
    """Recognize explicitly supported keyboard and mouse commands."""

    if not isinstance(message, str):
        return None

    text = message.lower().strip()
    text = re.sub(r"^hey\s+jarvis[\s,]*", "", text)
    text = re.sub(r"[.!?]+$", "", text).strip()

    # Type text into an approved application.
    match = re.fullmatch(
        r"(?:please\s+)?type\s+(.+?)\s+(?:in|into)\s+(.+)",
        text,
    )

    if match:
        content = match.group(1).strip()
        app_name = match.group(2).strip()

        # Remove matching surrounding quotation marks.
        if len(content) >= 2 and content[0] == content[-1]:
            if content[0] in ("'", '"'):
                content = content[1:-1]

        return {
            "operation": "type",
            "text": content,
            "application": app_name,
        }

    # Press a key or shortcut in an approved application.
    match = re.fullmatch(
        r"(?:please\s+)?press\s+(.+?)\s+in\s+(.+)",
        text,
    )

    if match:
        return {
            "operation": "press",
            "key": match.group(1).strip(),
            "application": match.group(2).strip(),
        }

    # Move mouse.
    match = re.fullmatch(
        r"(?:please\s+)?move\s+mouse\s+to\s+(\d+)\s*,\s*(\d+)",
        text,
    )

    if match:
        return {
            "operation": "move_mouse",
            "x": int(match.group(1)),
            "y": int(match.group(2)),
        }

    # Double click.
    match = re.fullmatch(
        r"(?:please\s+)?double\s+click\s+at\s+(\d+)\s*,\s*(\d+)",
        text,
    )

    if match:
        return {
            "operation": "double_click",
            "x": int(match.group(1)),
            "y": int(match.group(2)),
        }

    # Right click.
    match = re.fullmatch(
        r"(?:please\s+)?right\s+click\s+at\s+(\d+)\s*,\s*(\d+)",
        text,
    )

    if match:
        return {
            "operation": "right_click",
            "x": int(match.group(1)),
            "y": int(match.group(2)),
        }

    # Left click.
    match = re.fullmatch(
        r"(?:please\s+)?click\s+at\s+(\d+)\s*,\s*(\d+)",
        text,
    )

    if match:
        return {
            "operation": "click",
            "x": int(match.group(1)),
            "y": int(match.group(2)),
        }

    # Scroll.
    match = re.fullmatch(
        r"(?:please\s+)?scroll\s+(up|down)(?:\s+(\d+)\s+times?)?",
        text,
    )

    if match:
        return {
            "operation": "scroll",
            "direction": match.group(1),
            "clicks": int(match.group(2) or 3),
        }

    return None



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



def recognize_file_command(message: str):
    """
    Recognize safe file and folder listing commands.

    Supported locations:
        Desktop
        Documents
        Downloads
    """

    if not isinstance(message, str):
        return None

    text = message.lower().strip()

    # Remove the wake phrase if present.
    text = re.sub(
        r"^hey\s+jarvis[\s,]*",
        "",
        text
    )

    text = re.sub(r"[.!?]+$", "", text).strip()

    match = re.fullmatch(
        r"(?:please\s+)?"
        r"(?:show|list|display)"
        r"(?:\s+me)?\s+"
        r"(?:the\s+)?"
        r"(?P<kind>files|folders|contents|items)\s+"
        r"(?:in|on|inside|under)\s+"
        r"(?:my\s+)?"
        r"(?P<folder>desktop|documents|downloads)"
        r"(?:[\\/](?P<relative>[^.!?]+))?"
        r"(?:\s+(?:folder|directory))?",
        text
    )

    if not match:
        return None

    kind = match.group("kind")

    relative_path = (
        match.group("relative") or ""
    ).strip()

    relative_path = re.sub(
        r"\s+(?:folder|directory)$",
        "",
        relative_path
    ).strip()

    item_type = {
        "files": "files",
        "folders": "folders",
        "contents": "all",
        "items": "all",
    }[kind]

    return {
        "operation": "list_directory",
        "folder": match.group("folder"),
        "relative_path": relative_path,
        "item_type": item_type,
    }



def recognize_open_directory_command(message: str):
    """
    Recognize commands for opening approved directories.

    Examples:
        Open Downloads
        Open Documents
        Open my JARVIS folder on Desktop
        Open Projects folder in Documents
        Open the folder inside Documents called Projects
    """

    if not isinstance(message, str):
        return None

    text = message.lower().strip()

    # Remove wake phrase.
    text = re.sub(
        r"^hey\s+jarvis[\s,]*",
        "",
        text,
    )

    text = re.sub(r"[.!?]+$", "", text).strip()

    # Case 1: Open an approved root directory.
    root_match = re.fullmatch(
        r"(?:please\s+)?open\s+"
        r"(?:(?:my|the)\s+)?"
        r"(?P<folder>desktop|documents|downloads)"
        r"(?:\s+(?:folder|directory))?",
        text,
    )

    if root_match:
        return {
            "operation": "open_directory",
            "folder": root_match.group("folder"),
            "relative_path": "",
        }

    # Case 2: Open a named folder inside an approved root.
    named_match = re.fullmatch(
        r"(?:please\s+)?open\s+"
        r"(?:(?:my|the)\s+)?"
        r"(?P<relative>.+?)"
        r"\s+(?:folder\s+)?"
        r"(?:on|in|inside|under)\s+"
        r"(?:(?:my|the)\s+)?"
        r"(?P<folder>desktop|documents|downloads)",
        text,
    )

    if named_match:
        relative_path = named_match.group("relative").strip()

        relative_path = re.sub(
            r"\s+(?:folder|directory)$",
            "",
            relative_path,
        ).strip()

        if not relative_path:
            return None

        return {
            "operation": "open_directory",
            "folder": named_match.group("folder"),
            "relative_path": relative_path,
        }

    # Case 3: Open a folder described as being inside a location.
    called_match = re.fullmatch(
        r"(?:please\s+)?open\s+"
        r"(?:the\s+)?(?:folder|directory)\s+"
        r"(?:inside|in|on)\s+"
        r"(?P<folder>desktop|documents|downloads)\s+"
        r"(?:called|named)\s+"
        r"(?P<relative>.+)",
        text,
    )

    if called_match:
        return {
            "operation": "open_directory",
            "folder": called_match.group("folder"),
            "relative_path": called_match.group("relative").strip(),
        }

    return None




def recognize_open_file_command(message: str):
    """Recognize requests to open files inside approved directories."""

    if not isinstance(message, str):
        return None

    text = message.strip()

    text = re.sub(
        r"^hey\s+jarvis[\s,]*",
        "",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(r"[.!?]+$", "", text).strip()

    match = re.fullmatch(
        r"(?:please\s+)?open\s+"
        r"(?P<file>.+?)\s+"
        r"(?:in|inside|on|under)\s+"
        r"(?:(?:my|the)\s+)?"
        r"(?P<folder>desktop|documents|downloads)"
        r"(?P<subpath>(?:[\\/].+)?)",
        text,
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    relative_path = match.group("file").strip()
    folder = match.group("folder").lower()
    subpath = match.group("subpath").strip()

    # Remove optional "the file" prefix.
    relative_path = re.sub(
        r"^(?:the\s+)?file\s+",
        "",
        relative_path,
        flags=re.IGNORECASE,
    ).strip()

    # Remove surrounding quotation marks.
    if (
        len(relative_path) >= 2
        and relative_path[0] == relative_path[-1]
        and relative_path[0] in ('"', "'")
    ):
        relative_path = relative_path[1:-1].strip()

    if not relative_path:
        return None

    explicit_file = bool(
        re.search(
            r"\bfile\s+",
            text,
            re.IGNORECASE,
        )
    )

    has_extension = bool(
        re.search(r"\.[A-Za-z0-9]{1,12}$", relative_path)
    )

    if not explicit_file and not has_extension:
        return None

    if subpath:
        relative_path = subpath.lstrip("\\/") + "/" + relative_path

    return {
        "operation": "open_file",
        "folder": folder,
        "relative_path": relative_path,
    }



def recognize_create_file_command(message: str):
    """Recognize requests to create files in approved directories."""

    if not isinstance(message, str):
        return None

    text = message.strip()

    # Remove the wake phrase.
    text = re.sub(
        r"^hey\s+jarvis[\s,]*",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()

    # Remove sentence punctuation only when no content is supplied.
    if not re.search(
        r"\s+(?:containing|with\s+(?:the\s+)?content)\s+",
        text,
        flags=re.IGNORECASE,
    ):
        text = re.sub(r"[.!?]+$", "", text).strip()

    match = re.fullmatch(
        r"(?:please\s+)?create\s+"
        r"(?:(?:a|an)\s+)?"
        r"(?:new\s+)?"
        r"(?:file\s+(?:(?:called|named)\s+)?)?"
        r"(?P<file>.+?)\s+"
        r"(?:in|inside|on|under)\s+"
        r"(?:(?:my|the)\s+)?"
        r"(?P<folder>desktop|documents|downloads)"
        r"(?P<subpath>(?:[\\/][^.!?]+)?)"
        r"(?:\s+(?:containing|with\s+(?:the\s+)?content)\s+"
        r"(?P<content>[\s\S]*))?",
        text,
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    filename = match.group("file").strip()
    folder = match.group("folder").lower()
    subpath = (match.group("subpath") or "").strip()
    content = match.group("content")

    # Remove surrounding quotation marks from the filename.
    if (
        len(filename) >= 2
        and filename[0] == filename[-1]
        and filename[0] in ('"', "'")
    ):
        filename = filename[1:-1].strip()

    if not filename:
        return None

    # Remove surrounding quotation marks from content only
    # when they enclose the entire content.
    if (
        content is not None
        and len(content) >= 2
        and content[0] == content[-1]
        and content[0] in ('"', "'")
    ):
        content = content[1:-1]

    # Add the optional subdirectory to the relative file path.
    if subpath:
        filename = subpath.lstrip("\\/") + "/" + filename

    return {
        "operation": "create_file",
        "folder": folder,
        "relative_path": filename,
        "content": content if content is not None else "",
    }



def recognize_search_command(message: str):
    """Recognize file and folder search requests in approved locations."""

    if not isinstance(message, str):
        return None

    text = message.strip()

    text = re.sub(
        r"^hey\s+jarvis[\s,]*",
        "",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(r"[.!?]+$", "", text).strip()

    # Require an explicit search location.
    location_match = re.fullmatch(
        r"(?P<request>.+?)\s+"
        r"(?:in|inside|on|under)\s+"
        r"(?:(?:my|the)\s+)?"
        r"(?P<folder>desktop|documents|downloads)"
        r"(?:[\\/](?P<relative>.+))?",
        text,
        flags=re.IGNORECASE,
    )

    if not location_match:
        return None

    request = location_match.group("request").strip()
    folder = location_match.group("folder").lower()
    relative_path = (location_match.group("relative") or "").strip()

    query = ""
    extension = None
    item_type = "all"

    # Case 1: Find all PDF files / search for PDF files.
    extension_match = re.fullmatch(
        r"(?:please\s+)?"
        r"(?:find|search(?:\s+for)?)\s+"
        r"(?:all\s+)?"
        r"(?P<extension>[a-z0-9]{1,12})\s+"
        r"files",
        request,
        flags=re.IGNORECASE,
    )

    if extension_match:
        extension =(f".{extension_match.group(1).lower().lstrip('.')}"
                    if extension_match
                    else None)
        item_type = "files"

    else:
        # Case 2: Find folders named Projects.
        folder_match = re.fullmatch(
            r"(?:please\s+)?"
            r"(?:find|search(?:\s+for)?)\s+"
            r"(?:all\s+)?"
            r"folders?\s+"
            r"(?:(?:named|called)\s+)?"
            r"(?P<query>.+)",
            request,
            flags=re.IGNORECASE,
        )

        if folder_match:
            query = folder_match.group("query").strip()
            item_type = "folders"

        else:
            # Case 3: Find files named or matching a term.
            file_match = re.fullmatch(
                r"(?:please\s+)?"
                r"(?:find|search(?:\s+for)?)\s+"
                r"(?:(?:all\s+)?files?\s+"
                r"(?:(?:named|called|containing)\s+)?)?"
                r"(?P<query>.+)",
                request,
                flags=re.IGNORECASE,
            )

            if not file_match:
                return None

            query = file_match.group("query").strip()

            # Remove optional introductory words.
            query = re.sub(
               r"^(?:(?:my|the|word|name)\s+)+",
                "",
                query,
                flags=re.IGNORECASE,
            ).strip()

            if query.lower().startswith("containing word "):
                query = query[len("containing word "):].strip()

            if query.lower().startswith("containing "):
                query = query[len("containing "):].strip()

            if not query:
                return None

    return {
        "operation": "search_directory",
        "folder": folder,
        "relative_path": relative_path,
        "query": query,
        "extension": extension,
        "item_type": item_type,
    }




def recognize_navigation_command(message: str):
    """Recognize commands that use the current navigation location."""

    if not isinstance(message, str):
        return None

    text = message.lower().strip()

    text = re.sub(
        r"^hey\s+jarvis[\s,]*",
        "",
        text,
    )

    text = re.sub(r"[.!?]+$", "", text).strip()

    # Show files, folders, or all contents in the current location.
    match = re.fullmatch(
        r"(?:please\s+)?"
        r"(?:show|list|display)"
        r"(?:\s+me)?\s+"
        r"(?:the\s+)?"
        r"(?P<kind>files|folders|contents|items)",
        text,
    )

    if match:
        kind = match.group("kind")

        return {
            "operation": "list_current",
            "item_type": {
                "files": "files",
                "folders": "folders",
                "contents": "all",
                "items": "all",
            }[kind],
        }

    # Go back to the parent directory.
    if text in (
        "go back",
        "go to parent folder",
        "go to parent directory",
        "back",
    ):
        return {"operation": "go_back"}

    # Report current location.
    if text in (
        "where am i",
        "what folder am i in",
        "what directory am i in",
        "current location",
    ):
        return {"operation": "where_am_i"}

    return None



def handle_navigation_command(command, session_id):
    """Execute navigation commands using session-specific state."""

    if not session_id:
        return {
            "success": False,
            "action": "navigation",
            "application": None,
            "message": "A conversation session is required for navigation.",
            "details": {},
        }

    state = get_navigation_state(session_id)

    operation = command["operation"]

    if state is None:
        return {
            "success": False,
            "action": "navigation",
            "application": None,
            "message": (
                "No current directory is selected. "
                "Open Desktop, Documents, or Downloads first."
            ),
            "details": {},
        }

    folder_name = state["folder_name"]
    relative_path = state["relative_path"]

    # Always revalidate saved navigation state.
    directory, error = resolve_allowed_path(
        folder_name,
        relative_path,
    )

    if error:
        clear_navigation_state(session_id)

        return {
            "success": False,
            "action": "navigation",
            "application": None,
            "message": (
                "Your previous directory is no longer accessible. "
                "Navigation state has been cleared. "
                "Open an approved directory to continue."
            ),
            "details": {"error": error},
        }

    # Report the current location.
    if operation == "where_am_i":

        location = f"{folder_name}/{relative_path}" if relative_path else folder_name

        return {
            "success": True,
            "action": "where_am_i",
            "application": None,
            "message": f"You are currently in {location}.",
            "details": {
                "folder": folder_name,
                "relative_path": relative_path,
                "directory": str(directory),
            },
        }

    # Navigate to the parent directory.
    if operation == "go_back":

        from pathlib import Path

        parent = str(Path(relative_path).parent)

        if parent == ".":
            parent = ""

        if parent == relative_path:
            return {
                "success": False,
                "action": "go_back",
                "application": None,
                "message": "You are already at the root of this directory.",
                "details": {
                    "folder": folder_name,
                    "relative_path": relative_path,
                },
            }

        parent_directory, error = resolve_allowed_path(
            folder_name,
            parent,
        )

        if error:
            clear_navigation_state(session_id)

            return {
                "success": False,
                "action": "go_back",
                "application": None,
                "message": "Unable to navigate to the parent directory.",
                "details": {"error": error},
            }

        result = open_directory(
            folder_name,
            parent,
        )

        if not result["success"]:
            return {
                "success": False,
                "action": "go_back",
                "application": None,
                "message": result["message"],
                "details": result,
            }

        set_navigation_state(
            session_id,
            folder_name,
            parent,
        )

        location = f"{folder_name}/{parent}" if parent else folder_name

        return {
            "success": True,
            "action": "go_back",
            "application": "File Explorer",
            "message": f"Moved back to {location}.",
            "details": result,
        }

    # List the current directory.
    if operation == "list_current":

        result = list_directory(
            folder_name=folder_name,
            relative_path=relative_path,
            item_type=command["item_type"],
        )

        if result["success"]:
            items = result["items"]

            names = [
                item["name"]
                for item in items[:10]
            ]

            if names:
                result["message"] += " Items: " + ", ".join(names) + "."

                if len(items) > 10:
                    result["message"] += (
                        f" And {len(items) - 10} more in this listing."
                    )
            else:
                result["message"] += " The directory is empty."

        return {
            "success": result["success"],
            "action": "list_directory",
            "application": None,
            "message": result["message"],
            "details": result,
        }

    return None



def handle_desktop_command(message: str, session_id=None):
    """Route recognized commands to approved desktop functions."""

    if not isinstance(message, str):
        return None

    
   # 1. File and folder listing
    file_command = recognize_file_command(message)

    if file_command is not None:
        result = list_directory(
            folder_name=file_command["folder"],
            relative_path=file_command["relative_path"],
            item_type=file_command["item_type"],
        )

        if result["success"] and session_id:
            set_navigation_state(
                session_id,
                file_command["folder"],
                file_command["relative_path"],
            )

        if result["success"]:
            items = result["items"]

            names = [
                item["name"]
                for item in items[:10]
            ]

            if names:
                preview = ", ".join(names)
                result["message"] += f" Items: {preview}."

                if len(items) > 10:
                    result["message"] += (
                        f" And {len(items) - 10} more "
                        "in this listing."
                    )
            else:
                result["message"] += " The directory is empty."

            if result.get("truncated"):
                result["message"] += (
                    " The listing is limited to the first "
                    "100 matching items."
                )

        return {
            "success": result["success"],
            "action": "list_directory",
            "application": None,
            "message": result["message"],
            "details": result,
        }


    
        # Search files and folders in approved locations.
    search_command = recognize_search_command(message)

    if search_command is not None:
        result = search_directory(
            folder_name=search_command["folder"],
            query=search_command["query"],
            relative_path=search_command["relative_path"],
            extension=search_command["extension"],
            item_type=search_command["item_type"],
        )

        if result["success"]:
            items = result["items"]

            if items:
                preview = []

                for item in items[:10]:
                    preview.append(
                        f"{item['name']} ({item['type']})"
                    )

                result["message"] += (
                    " Matches: " + ", ".join(preview) + "."
                )

                if len(items) > 10:
                    result["message"] += (
                        f" And {len(items) - 10} more results."
                    )
                

        return {
            "success": result["success"],
            "action": "search_directory",
            "application": None,
            "message": result["message"],
            "details": result,
        }


    # Create a new file in an approved directory.
    create_command = recognize_create_file_command(message)

    if create_command is not None:
        result = create_file(
            folder_name=create_command["folder"],
            relative_path=create_command["relative_path"],
            content=create_command["content"],
        )

        return {
            "success": result["success"],
            "action": "create_file",
            "application": None,
            "message": result["message"],
            "details": result,
        }



    
    #2. Open a file inside an approved directory.
    file_open_command = recognize_open_file_command(message)

    if file_open_command is not None:
        relative_path = file_open_command["relative_path"]

        result = open_file(
            folder_name=file_open_command["folder"],
            relative_path=relative_path,
        )

        if result["success"] and session_id:
            # Store the containing directory, not the file itself.
            normalized_path = relative_path.replace("\\", "/")

            parent_path = (
                normalized_path.rsplit("/", 1)[0]
                if "/" in normalized_path
                else ""
            )

            set_navigation_state(
                session_id,
                file_open_command["folder"],
                parent_path,
            )

        return {
            "success": result["success"],
            "action": "open_file",
            "application": None,
            "message": result["message"],
            "details": result,
        }

    


    # 3. Open an approved directory in File Explorer.
    open_command = recognize_open_directory_command(message)

    if open_command is not None:
        result = open_directory(
            folder_name=open_command["folder"],
            relative_path=open_command["relative_path"],
        )

        if result["success"] and session_id:
            set_navigation_state(
                session_id,
                open_command["folder"],
                open_command["relative_path"],
         )

        return {
            "success": result["success"],
            "action": "open_directory",
            "application": "File Explorer",
            "message": result["message"],
            "details": result,
        }


    # 1. Keyboard and mouse commands.
    input_command = recognize_input_command(message)

    if input_command is not None:

        operation = input_command["operation"]

        if operation == "type":
            result = type_text_in_application(
                input_command["text"],
                input_command["application"],
            )

        elif operation == "press":
            result = press_key_in_application(
                input_command["key"],
                input_command["application"],
            )

        elif operation == "move_mouse":
            result = move_mouse(
                input_command["x"],
                input_command["y"],
            )

        elif operation == "click":
            result = click_mouse(
                input_command["x"],
                input_command["y"],
                button="left",
            )

        elif operation == "double_click":
            result = click_mouse(
                input_command["x"],
                input_command["y"],
                button="left",
                clicks=2,
            )

        elif operation == "right_click":
            result = click_mouse(
                input_command["x"],
                input_command["y"],
                button="right",
            )

        elif operation == "scroll":
            result = scroll_mouse(
                input_command["direction"],
                input_command["clicks"],
            )

        else:
            return None

        return {
            "success": result["success"],
            "action": result.get("action", operation),
            "application": result.get("application"),
            "message": result["message"],
            "details": result,
        }

            # Session-specific navigation commands.
    navigation_command = recognize_navigation_command(message)

    if navigation_command is not None:
        return handle_navigation_command(
            navigation_command,
            session_id,
        )

    # 2. Window-management commands.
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

    # 3. Application launching.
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
