# client.py
import asyncio
from fastmcp import Client

async def main():
    async with Client("http://localhost:8000/mcp") as client:
        print(await client.list_tools())
        print(await client.call_tool("roll_dice", {"n_dice": 3}))
        print(await client.call_tool("add_numbers", {"a": 2, "b": 3}))

asyncio.run(main())