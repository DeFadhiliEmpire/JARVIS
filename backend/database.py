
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
