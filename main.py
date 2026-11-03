import random
from fastmcp import FastMCP

mcp = FastMCP(name="Test Remote Server")

@mcp.tool
def roll_dice(n_dice: int = 1) -> list[int]:
    "Roll a dice n_dice times and get output"
    return [random.randint(1, 6) for _ in range(n_dice)]

@mcp.tool
def add_numbers(a: float, b: float) -> float:
    "Add 2 numbers"
    return a+b

@mcp.resource("info://server")
def server_info() -> str:
    """Get info about the server"""
    return "Hello from test-remote-server!"

if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=8000, path="/mcp")