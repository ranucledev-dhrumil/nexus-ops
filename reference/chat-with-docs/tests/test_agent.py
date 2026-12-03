"""Stage 4: pytest checks for grounding, resume Q&A, list queries, and MCP."""

from src.agent import ask
from src.rag import retrieve_docs


def _normalize(text: str) -> str:
    """Normalize Unicode hyphens/spaces that LLMs sometimes emit."""
    return (
        text.replace("\u2011", "-")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u202f", " ")
        .lower()
    )


def test_rag_returns_not_found_for_off_topic():
    """Off-topic queries above MAX_DISTANCE must return the explicit not-found string."""
    assert retrieve_docs("What is the recipe for chocolate cake?") == "No relevant documents found."


def test_agent_answers_directly_without_rag():
    """Simple math should be answered directly without calling MCP search_docs."""
    answer, used_retrieval = ask("What is 2 + 2?")
    assert used_retrieval is False
    assert "4" in answer


def test_agent_germany_pto_does_not_hallucinate():
    """The Germany PTO question must not invent facts and must say docs don't cover it."""
    answer, used_retrieval = ask("Tell me about PTO in Germany")
    norm = _normalize(answer)
    assert used_retrieval is True
    assert "not cover" in norm or "no relevant" in norm
    assert "40-hour" not in norm
    assert "forfeited" not in norm


def test_agent_who_is_dhrumil():
    """Identity question should retrieve and return key bio facts + citation."""
    answer, used_retrieval = ask("Who is Dhrumil?")
    norm = _normalize(answer)
    assert used_retrieval is True
    assert "asodiya" in norm
    assert "ahmedabad" in norm
    assert "dhrumil_resume.md" in norm


def test_agent_dhrumil_skills():
    """Skills question should retrieve Skills chunk and list core technologies."""
    answer, used_retrieval = ask("What are Dhrumil's skills?")
    norm = _normalize(answer)
    assert used_retrieval is True
    assert "java" in norm
    assert "spring boot" in norm
    assert "postgresql" in norm


def test_agent_dhrumil_projects_list():
    """List question about projects should retrieve multiple projects."""
    answer, used_retrieval = ask("What projects did he do?")
    norm = _normalize(answer)
    assert used_retrieval is True
    assert "finanger" in norm
    assert "formbuilder3" in norm


def test_agent_where_does_he_work_right_now():
    """Current-work question should report the Jun-2026 internship and note no other employer."""
    answer, used_retrieval = ask("Where does Dhrumil work right now?")
    norm = _normalize(answer)
    assert used_retrieval is True
    assert "silver touch" in norm
    assert "30-jun-2026" in norm or "jun-2026" in norm
    assert "no other" in norm or "not mention" in norm or "does not cover" in norm
