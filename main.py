
import os
import json
from contextlib import asynccontextmanager

from fastmcp import FastMCP

from database import initialize_database, get_database_client


CATEGORIES_PATH = os.path.join(
    os.path.dirname(__file__),
    "categories.json",
)


@asynccontextmanager
async def lifespan(server):
    """Initialize the Turso database when the server starts."""

    await initialize_database()
    print("Expense Tracker connected to Turso successfully")

    yield {}


mcp = FastMCP(
    "ExpenseTracker",
    lifespan=lifespan,
)


@mcp.tool()
async def add_expense(
    date: str,
    amount: float,
    category: str,
    subcategory: str = "",
    note: str = "",
):
    """Add a new expense entry to the database."""

    try:
        async with get_database_client() as client:
            result = await client.execute(
                """
                INSERT INTO expenses(
                    date, amount, category, subcategory, note
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (date, amount, category, subcategory, note),
            )

            return {
                "status": "success",
                "id": result.last_insert_rowid,
                "message": "Expense added successfully",
            }

    except Exception as e:
        return {
            "status": "error",
            "message": f"Database error: {str(e)}",
        }


@mcp.tool()
async def list_expenses(
    start_date: str,
    end_date: str,
):
    """List expense entries within an inclusive date range."""

    try:
        async with get_database_client() as client:
            result = await client.execute(
                """
                SELECT id, date, amount, category, subcategory, note
                FROM expenses
                WHERE date BETWEEN ? AND ?
                ORDER BY date DESC, id DESC
                """,
                (start_date, end_date),
            )

            columns = [
                "id",
                "date",
                "amount",
                "category",
                "subcategory",
                "note",
            ]

            return [
                dict(zip(columns, row))
                for row in result.rows
            ]

    except Exception as e:
        return {
            "status": "error",
            "message": f"Error listing expenses: {str(e)}",
        }


@mcp.tool()
async def summarize(
    start_date: str,
    end_date: str,
    category: str | None = None,
):
    """Summarize expenses by category within an inclusive date range."""

    try:
        async with get_database_client() as client:

            query = """
                SELECT
                    category,
                    SUM(amount) AS total_amount,
                    COUNT(*) AS count
                FROM expenses
                WHERE date BETWEEN ? AND ?
            """

            params = [start_date, end_date]

            if category:
                query += " AND category = ?"
                params.append(category)

            query += """
                GROUP BY category
                ORDER BY total_amount DESC
            """

            result = await client.execute(query, params)

            columns = [
                "category",
                "total_amount",
                "count",
            ]

            return [
                dict(zip(columns, row))
                for row in result.rows
            ]

    except Exception as e:
        return {
            "status": "error",
            "message": f"Error summarizing expenses: {str(e)}",
        }


@mcp.resource(
    "expense:///categories",
    mime_type="application/json",
)
def categories():
    """Return available expense categories."""

    try:
        default_categories = {
            "categories": [
                "Food & Dining",
                "Transportation",
                "Shopping",
                "Entertainment",
                "Bills & Utilities",
                "Healthcare",
                "Travel",
                "Education",
                "Business",
                "Other",
            ]
        }

        try:
            with open(CATEGORIES_PATH, "r", encoding="utf-8") as f:
                return f.read()

        except FileNotFoundError:
            return json.dumps(default_categories, indent=2)

    except Exception as e:
        return json.dumps({
            "error": f"Could not load categories: {str(e)}"
        })


if __name__ == "__main__":
    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=8000,
    )