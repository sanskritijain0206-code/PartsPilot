from typing import Optional

from langgraph.graph import END, START, StateGraph

from app.agents.nodes.bom_verifier import make_bom_verifier_node
from app.agents.nodes.build_test_agent import make_build_test_node
from app.agents.nodes.claim_extractor import make_claim_extractor_node
from app.agents.nodes.evidence_analyzer import make_evidence_analyzer_node
from app.agents.nodes.issue_drafter import make_issue_drafter_node
from app.agents.nodes.repo_analyzer import make_repo_analyzer_node
from app.agents.nodes.review_coordinator import make_review_coordinator_node
from app.agents.state import ReviewAgentState
from app.sandbox.runner import DockerSandboxRunner
from app.services.llm_service import BaseLLMProvider, get_llm_provider


def _route_on_error(next_node: str):
    def router(state: ReviewAgentState) -> str:
        if state.fatal_error:
            return END
        return next_node

    return router


def build_review_graph(
    llm_provider: Optional[BaseLLMProvider] = None,
    sandbox_runner: Optional[DockerSandboxRunner] = None,
):
    """
    Constructs and compiles the complete 7-Agent PartsPilot LangGraph workflow:
      1. repo_analyzer
      2. claim_extractor
      3. evidence_analyzer
      4. build_test_agent
      5. bom_verifier
      6. review_coordinator
      7. issue_drafter
    Includes conditional short-circuiting to END if a fatal error occurs.
    """
    provider = llm_provider or get_llm_provider()

    graph = StateGraph(ReviewAgentState)

    graph.add_node("repo_analyzer", make_repo_analyzer_node())
    graph.add_node("claim_extractor", make_claim_extractor_node(provider))
    graph.add_node("evidence_analyzer", make_evidence_analyzer_node(provider))
    graph.add_node("build_test_agent", make_build_test_node(sandbox_runner))
    graph.add_node("bom_verifier", make_bom_verifier_node())
    graph.add_node("review_coordinator", make_review_coordinator_node(provider))
    graph.add_node("issue_drafter", make_issue_drafter_node())

    graph.add_edge(START, "repo_analyzer")

    graph.add_conditional_edges(
        "repo_analyzer",
        _route_on_error("claim_extractor"),
        {"claim_extractor": "claim_extractor", END: END},
    )
    graph.add_conditional_edges(
        "claim_extractor",
        _route_on_error("evidence_analyzer"),
        {"evidence_analyzer": "evidence_analyzer", END: END},
    )
    graph.add_conditional_edges(
        "evidence_analyzer",
        _route_on_error("build_test_agent"),
        {"build_test_agent": "build_test_agent", END: END},
    )
    graph.add_conditional_edges(
        "build_test_agent",
        _route_on_error("bom_verifier"),
        {"bom_verifier": "bom_verifier", END: END},
    )
    graph.add_conditional_edges(
        "bom_verifier",
        _route_on_error("review_coordinator"),
        {"review_coordinator": "review_coordinator", END: END},
    )
    graph.add_conditional_edges(
        "review_coordinator",
        _route_on_error("issue_drafter"),
        {"issue_drafter": "issue_drafter", END: END},
    )
    graph.add_edge("issue_drafter", END)

    return graph.compile()
