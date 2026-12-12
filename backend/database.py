
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

# Locate the main JARVIS project directory.
BASE_DIR = Path(__file__).resolve().parent.parent

# Store the database outside the backend folder.
MEMORY_DIR = BASE_DIR / "memory"
MEMORY_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_PATH = MEMORY_DIR / "jarvis.db"


def get_connection():

    connection = sqlite3.connect(DATABASE_PATH)

    connection.row_factory = sqlite3.Row

    return connection


def initialize_database():

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL
                    CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,

                FOREIGN KEY(session_id)
                    REFERENCES sessions(session_id)
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_messages_session_id
            ON messages(session_id, id)
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS navigation_state (
                session_id TEXT PRIMARY KEY,
                folder_name TEXT NOT NULL
                    CHECK(folder_name IN (
                        'desktop',
                        'documents',
                        'downloads'
                    )),
                relative_path TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            )
        """)

        


def save_message(session_id, role, content):

    timestamp = datetime.now(
        timezone.utc
    ).isoformat()

    with get_connection() as connection:

        connection.execute(
            """
            INSERT OR IGNORE INTO sessions
            (session_id, created_at, updated_at)
            VALUES (?, ?, ?)
            """,
            (session_id, timestamp, timestamp)
        )

        connection.execute(
            """
            INSERT INTO messages
            (session_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (session_id, role, content, timestamp)
        )

        connection.execute(
            """
            UPDATE sessions
            SET updated_at = ?
            WHERE session_id = ?
            """,
            (timestamp, session_id)
        )


def get_conversation_history(session_id, limit=10):

    with get_connection() as connection:

        rows = connection.execute(
            """
            SELECT role, content
            FROM messages
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, limit)
        ).fetchall()

        # Reverse so the oldest message comes first.
        history = [
            {
                "role": row["role"],
                "content": row["content"]
            }
            for row in reversed(rows)
        ]

        return history


def get_all_sessions():

    with get_connection() as connection:

        rows = connection.execute(
            """
            SELECT session_id, created_at, updated_at
            FROM sessions
            ORDER BY updated_at DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]



def set_navigation_state(session_id, folder_name, relative_path=""):
    """Save the current directory for a conversation session."""

    if not isinstance(session_id, str) or not session_id.strip():
        raise ValueError("Invalid session ID.")

    if folder_name not in ("desktop", "documents", "downloads"):
        raise ValueError("Unapproved navigation directory.")

    if not isinstance(relative_path, str):
        raise ValueError("Invalid relative path.")

    timestamp = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO navigation_state (
                session_id,
                folder_name,
                relative_path,
                updated_at
            )
            VALUES (?, ?, ?, ?)

            ON CONFLICT(session_id)
            DO UPDATE SET
                folder_name = excluded.folder_name,
                relative_path = excluded.relative_path,
                updated_at = excluded.updated_at
            """,
            (
                session_id,
                folder_name,
                relative_path,
                timestamp,
            )
        )

    return {
        "session_id": session_id,
        "folder_name": folder_name,
        "relative_path": relative_path,
    }


def get_navigation_state(session_id):
    """Retrieve the current directory for a conversation session."""

    if not isinstance(session_id, str) or not session_id.strip():
        return None

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT folder_name, relative_path, updated_at
            FROM navigation_state
            WHERE session_id = ?
            """,
            (session_id,)
        ).fetchone()

    return dict(row) if row else None


def clear_navigation_state(session_id):
    """Clear navigation state for a conversation session."""

    if not isinstance(session_id, str) or not session_id.strip():
        return False

    with get_connection() as connection:
        cursor = connection.execute(
            """
            DELETE FROM navigation_state
            WHERE session_id = ?
            """,
            (session_id,)
        )

    return cursor.rowcount > 0    
