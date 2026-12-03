"""Step 2 & Stage 3: LangGraph agent loading its search tool from the MCP server."""

import asyncio
import sys
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from src.config import get_llm

SYSTEM_PROMPT = (
    "You are a helpful document Q&A assistant. "
    "Use `search_docs` for any question that may relate to the user's documents. "
    "Always write descriptive search queries (e.g., 'person background and profile' "
    "or 'technical projects list') rather than single words. "
    "Answer ONLY from the retrieved text—never invent details or add outside facts. "
    "State clearly what the documents do show, and if they do not cover part or all "
    "of the question (such as current status or missing details), say so explicitly. "
    "Cite the source filename (e.g. [filename.md]) for each claim. "
    "If `search_docs` returns 'No relevant documents found.', reply: "
    "'The documents do not cover this.' "
    "Only answer directly without searching for simple greetings or pure math."
)

# Launch our local MCP server over stdio whenever the agent runs
MCP_CONFIG = {
    "docs": {
        "command": sys.executable,
        "args": ["-m", "src.mcp_server"],
        "transport": "stdio",
    }
}


def _build_graph(tools):
    """Build the 2-node LangGraph decision agent using the given MCP tools."""
    llm_with_tools = get_llm().bind_tools(tools)

    def agent_node(state: MessagesState):
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
        response = llm_with_tools.invoke(messages)
        return {"messages": [response]}

    builder = StateGraph(MessagesState)
    builder.add_node("agent", agent_node)
    builder.add_node("tools", ToolNode(tools))

    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile()


async def run_agent(question: str) -> dict:
    """Connect to the MCP server, load search_docs, and run the LangGraph loop."""
    client = MultiServerMCPClient(MCP_CONFIG)
    tools = await client.get_tools()
    graph = _build_graph(tools)
    return await graph.ainvoke({"messages": [HumanMessage(content=question)]})


def invoke_agent(question: str) -> dict:
    """Synchronous wrapper returning the full LangGraph state dict."""
    return asyncio.run(run_agent(question))


def ask(question: str) -> tuple[str, bool]:
    """Run the agent on a question and return (final_answer, used_retrieval)."""
    result = invoke_agent(question)
    messages = result["messages"]
    used_retrieval = any(isinstance(m, ToolMessage) for m in messages)
    return messages[-1].content, used_retrieval


if __name__ == "__main__":
    for q in [
        "What is 2 + 2?",
        "What is the recipe for chocolate cake?",
    ]:
        answer, retrieved = ask(q)
        print(f"Q: {q}")
        print(f"Used MCP retrieval? {retrieved}")
        print(f"A: {answer}\n" + "-" * 50)
