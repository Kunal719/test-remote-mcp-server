
import os
import libsql_client


def get_database_client():
    """Create an authenticated Turso database client."""

    database_url = os.getenv("TURSO_DATABASE_URL")
    auth_token = os.getenv("TURSO_AUTH_TOKEN")

    if not database_url or not auth_token:
        raise RuntimeError(
            "TURSO_DATABASE_URL or TURSO_AUTH_TOKEN is missing"
        )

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


async def initialize_database():
    """Create the expenses table if it doesn't exist."""

    async with get_database_client() as client:
        await client.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                subcategory TEXT DEFAULT '',
                note TEXT DEFAULT ''
            )
        """)

        print("Turso database initialized successfully")
