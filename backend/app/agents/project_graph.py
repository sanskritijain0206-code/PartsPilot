from typing import Optional
from langgraph.graph import END, START, StateGraph

from app.agents.hardware_state import HardwareWorkflowState
from app.agents.inventory_agent import InventoryUnderstandingAgent
from app.agents.research_agent import ComponentResearchAgent
from app.agents.project_generator import ProjectGenerationAgent
from app.agents.compatibility_agent import CompatibilityVerificationAgent
from app.agents.codegen_agent import CodeGenerationAgent
from app.agents.build_repair_agent import BuildRepairAgent
from app.agents.ranking_agent import ProjectRankingAgent


def build_hardware_project_graph():
    """
    Constructs and compiles the complete 7-Agent PartsPilot Hardware Discovery & Verification Workflow:
      1. inventory_understanding (Agent 1)
      2. component_research (Agent 2)
      3. project_generation (Agent 3)
      4. compatibility_verification (Agent 4)
      5. code_generation (Agent 5)
      6. build_repair (Agent 6)
      7. project_ranking (Agent 7)
    """
    workflow = StateGraph(HardwareWorkflowState)

    # Node wrappers converting state dict/model
    def node_inventory(state: HardwareWorkflowState):
        return InventoryUnderstandingAgent.run(state)

    def node_research(state: HardwareWorkflowState):
        return ComponentResearchAgent.run(state)

    def node_generation(state: HardwareWorkflowState):
        return ProjectGenerationAgent.run(state)

    def node_compatibility(state: HardwareWorkflowState):
        return CompatibilityVerificationAgent.run(state)

    def node_codegen(state: HardwareWorkflowState):
        return CodeGenerationAgent.run(state)

    def node_build_repair(state: HardwareWorkflowState):
        return BuildRepairAgent.run(state)

    def node_ranking(state: HardwareWorkflowState):
        return ProjectRankingAgent.run(state)

    # Register nodes
    workflow.add_node("inventory_understanding", node_inventory)
    workflow.add_node("component_research", node_research)
    workflow.add_node("project_generation", node_generation)
    workflow.add_node("compatibility_verification", node_compatibility)
    workflow.add_node("code_generation", node_codegen)
    workflow.add_node("build_repair", node_build_repair)
    workflow.add_node("project_ranking", node_ranking)

    # Define execution graph sequence
    workflow.add_edge(START, "inventory_understanding")
    workflow.add_edge("inventory_understanding", "component_research")
    workflow.add_edge("component_research", "project_generation")
    workflow.add_edge("project_generation", "compatibility_verification")
    workflow.add_edge("compatibility_verification", "code_generation")
    workflow.add_edge("code_generation", "build_repair")
    workflow.add_edge("build_repair", "project_ranking")
    workflow.add_edge("project_ranking", END)

    return workflow.compile()


# Singleton compiled graph
hardware_project_graph = build_hardware_project_graph()
