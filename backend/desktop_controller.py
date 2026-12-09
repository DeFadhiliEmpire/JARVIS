import re
import platform
import subprocess
from datetime import datetime


# Only applications explicitly registered here can be launched.
# Never accept executable paths or shell commands from the AI model.
APP_ALLOWLIST = {
    "notepad": {
        "executable": "notepad.exe",
        "aliases": [
            "notepad",
            "text editor",
        ],
    },

    "calculator": {
        "executable": "calc.exe",
        "aliases": [
            "calculator",
            "calc",
        ],
    },

    "paint": {
        "executable": "mspaint.exe",
        "aliases": [
            "paint",
            "ms paint",
            "microsoft paint",
        ],
    },

    "file explorer": {
        "executable": "explorer.exe",
        "aliases": [
            "file explorer",
            "explorer",
            "files",
            "file manager",
        ],
    },

    "command prompt": {
        "executable": "cmd.exe",
        "aliases": [
            "command prompt",
            "cmd",
            "terminal",
        ],
    },
}



def normalize_app_name(name: str) -> str:
    return " ".join(name.lower().strip().split())


def open_application(app_name: str) -> dict:
    """
    Launch an approved Windows application.

    The AI can request an application by name, but it cannot
    supply an executable path or arbitrary command arguments.
    """

    if platform.system() != "Windows":
        return {
            "success": False,
            "message": "Desktop application control currently supports Windows only.",
        }

    if not isinstance(app_name, str) or not app_name.strip():
        return {
            "success": False,
            "message": "No application name was provided.",
        }

    requested_name = normalize_app_name(app_name)

    # Resolve the requested name against the allowlist.
    approved_app = None

    for canonical_name, config in APP_ALLOWLIST.items():
        accepted_names = [canonical_name] + config["aliases"]

        if requested_name in accepted_names:
            approved_app = (canonical_name, config)
            break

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
            "message": f"{canonical_name.capitalize()} could not be found on this computer.",
        }

    except OSError as error:
        return {
            "success": False,
            "message": f"Windows could not launch {canonical_name}: {error}",
        }


def recognize_desktop_command(message: str):
    """
    Recognize only explicitly supported desktop command patterns.

    Returns:
        Application name if this is an application-launch request.
        None if this is an ordinary conversation message.
    """

    if not isinstance(message, str):
        return None

    text = message.lower().strip()

    # Remove an optional wake phrase if speech recognition
    # includes it in the captured command.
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


def handle_desktop_command(message: str):
    """
    Recognize and execute an approved desktop command.

    Returns None for ordinary conversation.
    Returns an action result for recognized desktop commands.
    """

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