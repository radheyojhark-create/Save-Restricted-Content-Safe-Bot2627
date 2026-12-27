import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class DailyIssueTracker:
    def __init__(self, database_path: Path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_issues (
                    day TEXT NOT NULL,
                    source TEXT NOT NULL,
                    error_type TEXT NOT NULL,
                    occurrences INTEGER NOT NULL DEFAULT 0,
                    wait_total INTEGER NOT NULL DEFAULT 0,
                    wait_max INTEGER NOT NULL DEFAULT 0,
                    recovered INTEGER NOT NULL DEFAULT 0,
                    elapsed INTEGER NOT NULL DEFAULT 0,
                    summarized INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (day, source, error_type)
                )
                """
            )

    def _connect(self):
        return sqlite3.connect(self.database_path, timeout=5)

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def record(self, source: str, error_type: str, wait_seconds: int = 0):
        day = datetime.now(timezone.utc).date().isoformat()
        wait = max(0, int(wait_seconds))
        with self._lock, self._connection() as connection:
            connection.execute(
                """
                INSERT INTO daily_issues (
                    day, source, error_type, occurrences, wait_total, wait_max
                ) VALUES (?, ?, ?, 1, ?, ?)
                ON CONFLICT(day, source, error_type) DO UPDATE SET
                    occurrences = occurrences + 1,
                    wait_total = wait_total + excluded.wait_total,
                    wait_max = MAX(wait_max, excluded.wait_max),
                    summarized = 0
                """,
                (day, source, error_type, wait, wait),
            )
            row = connection.execute(
                """
                SELECT occurrences FROM daily_issues
                WHERE day = ? AND source = ? AND error_type = ?
                """,
                (day, source, error_type),
            ).fetchone()
        return day, row[0]

    def mark_status(self, day: str, source: str, error_type: str, status: str):
        status_columns = {
            "recovered": "recovered",
            "elapsed": "elapsed",
        }
        column = status_columns.get(status)
        if column is None:
            raise ValueError(f"Unsupported issue status: {status}")
        with self._lock, self._connection() as connection:
            connection.execute(
                f"""
                UPDATE daily_issues SET {column} = {column} + 1
                WHERE day = ? AND source = ? AND error_type = ?
                """,
                (day, source, error_type),
            )

    def pending_summary_rows(self, before_day: str):
        with self._lock, self._connection() as connection:
            return connection.execute(
                """
                SELECT day, source, error_type, occurrences, wait_total, wait_max,
                       recovered, elapsed
                FROM daily_issues
                WHERE day < ? AND summarized = 0
                ORDER BY day, occurrences DESC, source, error_type
                """,
                (before_day,),
            ).fetchall()

    def mark_summarized(self, rows):
        with self._lock, self._connection() as connection:
            connection.executemany(
                """
                UPDATE daily_issues SET summarized = 1
                WHERE day = ? AND source = ? AND error_type = ?
                """,
                [(row[0], row[1], row[2]) for row in rows],
            )
