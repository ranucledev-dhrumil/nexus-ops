"""Step 1: RAG pipeline — load docs, chunk, embed into Chroma, and retrieve."""

from pathlib import Path
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

from src.config import CHROMA_DIR, DOCS_DIR, MAX_DISTANCE, get_embeddings


def load_documents(docs_dir: str = DOCS_DIR) -> list[Document]:
    """Read all .md and .txt files from docs_dir into Document objects."""
    docs: list[Document] = []
    for path in sorted(Path(docs_dir).glob("*")):
        if path.suffix.lower() in {".md", ".txt"}:
            text = path.read_text(encoding="utf-8")
            docs.append(Document(page_content=text, metadata={"source": path.name}))
    return docs


def chunk_documents(
    docs: list[Document], chunk_size: int = 800, chunk_overlap: int = 100
) -> list[Document]:
    """Split markdown by headers first, then size-split while keeping heading text."""
    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("#", "H1"), ("##", "H2"), ("###", "H3")]
    )
    sub_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    chunks: list[Document] = []
    for doc in docs:
        source = doc.metadata.get("source", "unknown")
        sections = header_splitter.split_text(doc.page_content)

        # Derive document title from the first H1 heading, or fall back to filename
        doc_title = next(
            (s.metadata["H1"] for s in sections if s.metadata.get("H1")),
            Path(source).stem,
        )

        for sec in sections:
            h2 = sec.metadata.get("H2")
            h3 = sec.metadata.get("H3")
            section_parts = [p for p in (h2, h3) if p]
            prefix = f"{doc_title} | {' > '.join(section_parts)}" if section_parts else doc_title

            for piece in sub_splitter.split_text(sec.page_content):
                text = f"{prefix}\n{piece}"
                chunks.append(Document(page_content=text, metadata={"source": source}))
    return chunks


def get_vectorstore() -> Chroma:
    """Connect to the local Chroma vector database."""
    return Chroma(
        collection_name="docs",
        embedding_function=get_embeddings(),
        persist_directory=CHROMA_DIR,
    )


def build_index(force: bool = False) -> int:
    """Load, chunk, embed, and store documents in Chroma. Returns chunk count."""
    vectorstore = get_vectorstore()
    existing_count = vectorstore._collection.count()

    if existing_count > 0 and not force:
        return existing_count

    # Clear old chunks so re-indexing never creates duplicates
    if existing_count > 0:
        old_ids = vectorstore._collection.get()["ids"]
        if old_ids:
            vectorstore._collection.delete(ids=old_ids)

    docs = load_documents()
    chunks = chunk_documents(docs)
    vectorstore.add_documents(chunks)
    return len(chunks)


def retrieve_docs(query: str, k: int = 5) -> str:
    """Search Chroma for top-k chunks within MAX_DISTANCE and format them."""
    build_index(force=False)
    vectorstore = get_vectorstore()
    results = vectorstore.similarity_search_with_score(query, k=k)

    # Drop weak matches above our relevance threshold
    relevant = [(doc, score) for doc, score in results if score <= MAX_DISTANCE]
    if not relevant:
        return "No relevant documents found."

    formatted = []
    for doc, _score in relevant:
        source = doc.metadata.get("source", "unknown")
        formatted.append(f"[{source}]\n{doc.page_content}")
    return "\n\n---\n\n".join(formatted)


if __name__ == "__main__":
    count = build_index(force=True)
    print(f"Indexed {count} chunks into '{CHROMA_DIR}/'.\n")

    test_query = "How many PTO days do employees get?"
    print(f"Query: {test_query}\n")
    print(retrieve_docs(test_query))
