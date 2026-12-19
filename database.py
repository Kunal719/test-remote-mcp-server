import asyncio
import os
import hashlib
import json
import time

import libsql_client
import turso_serverless


def _get_database_credentials() -> tuple[str, str]:
    """Return the configured Turso URL and authentication token."""

    database_url = os.getenv("TURSO_DATABASE_URL")
    auth_token = os.getenv("TURSO_AUTH_TOKEN")

    if not database_url or not auth_token:
        raise RuntimeError(
            "TURSO_DATABASE_URL or TURSO_AUTH_TOKEN is missing"
        )

    return database_url, auth_token


def get_database_client():
    """Create the existing asynchronous libsql client."""

    database_url, auth_token = _get_database_credentials()

    if database_url.startswith("libsql://"):
        database_url = database_url.replace(
            "libsql://",
            "https://",
            1,
        )

    return libsql_client.create_client(
        database_url,
        auth_token=auth_token,
    )


def get_transaction_connection():
    """Create a synchronous transaction-capable Turso connection."""

    database_url, auth_token = _get_database_credentials()

    return turso_serverless.connect(
        database_url,
        auth_token=auth_token,
    )


def _is_retryable_conflict(exc: Exception) -> bool:
    """Identify transaction conflicts that may succeed on retry."""

    message = str(exc).lower()

    return any(
        term in message
        for term in (
            "locked",
            "busy",
            "conflict",
            "unique constraint",
            "primary key",
            "constraint failed",
            "transaction was rolled back",
        )
    )


def add_expense_idempotently(
    idempotency_key: str,
    date: str,
    amount: float,
    category: str,
    subcategory: str = "",
    note: str = "",
) -> dict:
    """Create an expense exactly once for a given idempotency key."""

    request_data = {
        "date": date,
        "amount": float(amount),
        "category": category,
        "subcategory": subcategory,
        "note": note,
    }

    canonical_request = json.dumps(
        request_data,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )

    request_hash = hashlib.sha256(
        canonical_request.encode("utf-8")
    ).hexdigest()

    max_attempts = 5

    for attempt in range(max_attempts):
        conn = get_transaction_connection()

        try:
            conn.execute("BEGIN")

            existing = conn.execute(
                """
                SELECT request_hash, result_json
                FROM expense_operations
                WHERE idempotency_key = ?
                """,
                (idempotency_key,),
            ).fetchone()

            if existing is not None:
                stored_hash, stored_result = existing
                conn.commit()

                if stored_hash != request_hash:
                    return {
                        "status": "error",
                        "code": "IDEMPOTENCY_KEY_REUSED",
                        "message": (
                            "This idempotency key was already used "
                            "with different expense details."
                        ),
                    }

                return json.loads(stored_result)

            conn.execute(
                """
                INSERT INTO expenses (
                    date,
                    amount,
                    category,
                    subcategory,
                    note
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    date,
                    amount,
                    category,
                    subcategory,
                    note,
                ),
            )

            expense_id = conn.execute(
                "SELECT last_insert_rowid()"
            ).fetchone()[0]

            result = {
                "status": "success",
                "id": expense_id,
                "message": "Expense added successfully",
            }

            conn.execute(
                """
                INSERT INTO expense_operations (
                    idempotency_key,
                    request_hash,
                    result_json
                )
                VALUES (?, ?, ?)
                """,
                (
                    idempotency_key,
                    request_hash,
                    json.dumps(result),
                ),
            )

            conn.commit()

            return result

        except Exception as exc:
            try:
                conn.rollback()
            except Exception:
                pass

            if (
                not _is_retryable_conflict(exc)
                or attempt == max_attempts - 1
            ):
                raise

            time.sleep(0.1 * (2 ** attempt))

        finally:
            conn.close()

    raise RuntimeError("Expense creation retry attempts exhausted")



def _initialize_expense_operations_table() -> None:
    """Create the idempotency table."""

    conn = get_transaction_connection()

    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS expense_operations (
                idempotency_key TEXT PRIMARY KEY,
                request_hash TEXT NOT NULL,
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()

    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise

    finally:
        conn.close()


async def initialize_database():
    """Initialize expenses and idempotency tables."""

    async with get_database_client() as client:
        await client.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                subcategory TEXT DEFAULT '',
                note TEXT DEFAULT ''
            )
            """
        )

    await asyncio.to_thread(
        _initialize_expense_operations_table
    )

    print("Turso database initialized successfully")