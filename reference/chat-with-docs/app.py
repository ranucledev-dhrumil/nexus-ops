"""Simple Streamlit UI to visualize how our LangGraph + MCP + RAG agent thinks."""

import streamlit as st
from langchain_core.messages import HumanMessage

from src.agent import invoke_agent
from src.config import MAX_DISTANCE
from src.rag import build_index, get_vectorstore

st.set_page_config(page_title="Chat With Your Docs", page_icon="📄")
st.title("Chat With Your Docs")

# Sidebar: re-index button + LangSmith link
with st.sidebar:
    st.header("Controls")
    if st.button("Re-index docs"):
        with st.spinner("Chunking & embedding docs..."):
            count = build_index(force=True)
        st.success(f"Indexed {count} chunks into Chroma!")

    st.divider()
    st.markdown(
        "**Observability (LangSmith)**\n\n"
        "Open [smith.langchain.com](https://smith.langchain.com) → "
        "project **`chat-with-docs`** to see the full trace."
    )

# Keep chat history across questions
if "history" not in st.session_state:
    st.session_state.history = []


def run_and_trace(question: str) -> dict:
    """Run the LangGraph + MCP agent and collect each search loop + distance scores."""
    result = invoke_agent(question)
    messages = result["messages"]

    searches = []
    vs = None  # Lazy-load Chroma only if the agent actually searches

    for msg in messages:
        tool_calls = getattr(msg, "tool_calls", None) or []
        for tc in tool_calls:
            query = tc.get("args", {}).get("query", "")
            if vs is None:
                vs = get_vectorstore()
            scored = vs.similarity_search_with_score(query, k=5)
            chunks = [
                (
                    doc.metadata.get("source", "unknown"),
                    float(score),
                    score <= MAX_DISTANCE,
                    doc.page_content,
                )
                for doc, score in scored
            ]
            no_good_match = not any(passed for _, _, passed, _ in chunks)
            searches.append(
                {"query": query, "chunks": chunks, "no_good_match": no_good_match}
            )

    answer = messages[-1].content

    if not searches:
        note = "Direct answer: the agent skipped RAG and answered from its own knowledge."
    elif all(s["no_good_match"] for s in searches):
        note = (
            f"Searched {len(searches)}x, but no chunk passed MAX_DISTANCE={MAX_DISTANCE} "
            "(not found)."
        )
    elif len(searches) == 1:
        note = "1 MCP search loop: retrieved matching chunks and answered with citations."
    else:
        note = f"{len(searches)} MCP search loops: searched, checked results, and searched again."

    return {
        "question": question,
        "answer": answer,
        "searches": searches,
        "note": note,
    }


# Handle new question from chat box
if prompt := st.chat_input("Ask a question about your docs..."):
    with st.spinner("Thinking (calling MCP server)..."):
        item = run_and_trace(prompt)
    st.session_state.history.append(item)

# Render chat history + "What happened" panel under each answer
for item in st.session_state.history:
    with st.chat_message("user"):
        st.write(item["question"])

    with st.chat_message("assistant"):
        st.write(item["answer"])
        st.caption(item["note"])

        with st.expander("What happened"):
            st.markdown(f"**1. My question:** {item['question']}")
            st.markdown(f"**2. Chose to search docs (via MCP)?** {'Yes' if item['searches'] else 'No'}")

            for idx, search in enumerate(item["searches"], start=1):
                st.markdown(f"**Loop {idx} — Search query written by model:** `{search['query']}`")
                if search["no_good_match"]:
                    st.warning(
                        f"No good match found (all chunks had distance > {MAX_DISTANCE}). "
                        "MCP returned: 'No relevant documents found.'"
                    )
                for source, score, passed, text in search["chunks"]:
                    status = "PASS" if passed else f"DROPPED (> {MAX_DISTANCE})"
                    st.markdown(
                        f"- `{source}` | distance = `{score:.4f}` (lower = closer) | **{status}**"
                    )
                    st.code(text, language="markdown")

            st.markdown("**Final answer:**")
            st.write(item["answer"])
