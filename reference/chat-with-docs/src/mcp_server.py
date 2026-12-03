"""Step 3: MCP server exposing our RAG retrieval as a reusable tool."""

from mcp.server.fastmcp import FastMCP
from src.rag import retrieve_docs

mcp = FastMCP("chat-with-docs")


@mcp.tool()
def search_docs(query: str, k: int = 5) -> str:
    """Search the local company & product documentation for relevant chunks."""
    return retrieve_docs(query, k=k)


if __name__ == "__main__":
    # Runs over stdio (standard input/output) for local MCP clients
    mcp.run()
