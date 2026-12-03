"""Loads environment variables and initializes our LLM and Embedding models."""

import os
from dotenv import load_dotenv
from langchain_litellm import ChatLiteLLM
from langchain_nvidia_ai_endpoints import ChatNVIDIA, NVIDIAEmbeddings

# Load variables from .env into os.environ
load_dotenv()

CHROMA_DIR = "chroma_db"
DOCS_DIR = "docs"
MAX_DISTANCE = 1.75  # Coarse noise filter; keeps valid matches (1.13-1.67), drops 1.86+ off-topic


def get_llm():
    """Return the chat model — uses LiteLLM gateway if LITELLM_MODEL is set."""
    litellm_model = os.getenv("LITELLM_MODEL")
    if litellm_model:
        # LiteLLM expects NVIDIA_NIM_API_KEY for nvidia_nim/* models
        if litellm_model.startswith("nvidia_nim/") and not os.getenv("NVIDIA_NIM_API_KEY"):
            os.environ["NVIDIA_NIM_API_KEY"] = os.getenv("NVIDIA_API_KEY", "")
        return ChatLiteLLM(model=litellm_model, temperature=0)

    return ChatNVIDIA(
        model="nvidia/nemotron-3.5-lightning-30b-a3b",
        api_key=os.getenv("NVIDIA_API_KEY"),
        temperature=0,  # 0 = deterministic, less hallucination
    )


def get_embeddings() -> NVIDIAEmbeddings:
    """Return the NVIDIA embedding model used to turn text into vectors."""
    return NVIDIAEmbeddings(
        model="nvidia/nemotron-3.5-embed-1b",
        api_key=os.getenv("NVIDIA_API_KEY"),
    )
