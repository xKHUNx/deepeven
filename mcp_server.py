"""An MCP server offering the same tools as agent.py, outside the agent.

agent.py starts this file as a subprocess and talks to it over stdin/stdout.
Run it on its own with: python mcp_server.py
"""
from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

import decoy_tools
import number_tools

# The server's name, sent to the client when it connects
mcp = FastMCP("IsEven")


# @mcp.tool() publishes a function as an MCP tool. FastMCP builds the input schema from the
# type hints, and the docstring becomes the description the LLM reads.
# Same order and descriptions as the local tools in agent.py: text_to_number, is_even, get_weather
@mcp.tool()
def text_to_number(
    text: Annotated[str, Field(description="The number as written, e.g. 'thirty million' or '3 million'")],
) -> int:
    """Convert a number written in words or digits (e.g. 'thirty million', '3 million') into an integer."""
    return number_tools.text_to_number(text)


@mcp.tool()
def is_even(number: Annotated[int, Field(description="The integer to check")]) -> bool:
    """Check if an integer is even. Always pass a plain integer, not a string."""
    return number_tools.is_even(number)


# A decoy: irrelevant to isEven, to check the agent picks the right tool
@mcp.tool()
def get_weather(city: Annotated[str, Field(description="The city, e.g. 'Kuala Lumpur'")]) -> str:
    """Get the current weather for a city."""
    return decoy_tools.get_weather(city)


if __name__ == "__main__":
    mcp.run()  # stdio transport by default
