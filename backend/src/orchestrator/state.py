"""
LangGraph State Management
Defines the state structure for the document generation workflow
"""
from typing import TypedDict, List, Dict, Optional, Literal
from datetime import datetime


class ResearchResult(TypedDict):
    """Single research result"""
    title: str
    url: str
    content: str
    relevance_score: float
    timestamp: datetime


class OutlineSection(TypedDict):
    """Section in document outline"""
    section_id: str
    title: str
    description: str
    estimated_pages: int
    subsections: List[str]
    keywords: List[str]


class DocumentSection(TypedDict):
    """Generated document section"""
    section_id: str
    title: str
    content: str
    word_count: int
    sources: List[str]
    quality_score: float
    approved: bool


class UserRequirements(TypedDict):
    """User-provided requirements"""
    topic: str
    document_type: Optional[str]  # academic, business, technical
    target_audience: Optional[str]
    technical_level: Optional[str]  # beginner, intermediate, advanced
    target_pages: Optional[int]
    focus_areas: Optional[List[str]]
    tone: Optional[str]  # formal, casual, technical
    additional_notes: Optional[str]


class AgentState(TypedDict):
    """
    Main state for the document generation workflow
    
    This state is passed between all agents in the LangGraph
    """
    
    # Workflow Control
    current_phase: Literal[
        "chat",
        "gathering_requirements",
        "planning",
        "researching",
        "outlining",
        "writing",
        "editing",
        "quality_check",
        "finalizing",
        "completed",
        "error"
    ]
    
    # User Interaction
    user_requirements: UserRequirements
    conversation_history: List[Dict[str, str]]
    pending_user_approval: Optional[str]  # What needs approval
    
    # Planning Phase
    outline: Optional[List[OutlineSection]]
    outline_approved: bool
    
    # Research Phase
    research_queries: List[str]
    research_results: List[ResearchResult]
    knowledge_base_ready: bool
    
    # Writing Phase
    sections_to_write: List[str]  # Section IDs
    completed_sections: List[DocumentSection]
    current_section: Optional[str]  # Section being written
    
    # Quality Control
    quality_issues: List[Dict[str, str]]
    revision_count: int
    
    # Final Document
    final_document: Optional[str]  # Full markdown
    document_metadata: Optional[Dict]
    export_formats: List[str]  # docx, pdf
    
    # Metrics & Monitoring
    start_time: datetime
    end_time: Optional[datetime]
    total_tokens_used: int
    total_api_calls: int
    
    # Error Handling
    errors: List[str]
    retry_count: int
    
    # Agent Communication
    agent_messages: List[Dict]  # Inter-agent messages


def create_initial_state(topic: Optional[str] = None) -> AgentState:
    """Create initial state for a new document generation workflow"""
    return AgentState(
        current_phase="gathering_requirements" if topic else "chat",
        user_requirements=UserRequirements(
            topic=topic or "General Chat",
            document_type=None,
            target_audience=None,
            technical_level=None,
            target_pages=None,
            focus_areas=None,
            tone=None,
            additional_notes=None
        ),
        conversation_history=[],
        pending_user_approval=None,
        outline=None,
        outline_approved=False,
        research_queries=[],
        research_results=[],
        knowledge_base_ready=False,
        sections_to_write=[],
        completed_sections=[],
        current_section=None,
        quality_issues=[],
        revision_count=0,
        final_document=None,
        document_metadata=None,
        export_formats=["docx", "pdf"],
        start_time=datetime.now(),
        end_time=None,
        total_tokens_used=0,
        total_api_calls=0,
        errors=[],
        retry_count=0,
        agent_messages=[]
    )


def format_state_for_display(state: AgentState) -> Dict:
    """Format state for frontend display"""
    # Serialize nested objects for display
    serializable_results = []
    for r in state.get("research_results", []):
        r_copy = dict(r).copy()
        if isinstance(r_copy.get("timestamp"), datetime):
            r_copy["timestamp"] = r_copy["timestamp"].isoformat()
        serializable_results.append(r_copy)

    return {
        "phase": state["current_phase"],
        "progress": calculate_progress(state),
        "outline_ready": state["outline_approved"],
        "sections_completed": len(state["completed_sections"]),
        "total_sections": len(state.get("sections_to_write", []) or []),
        "pending_approval": state["pending_user_approval"],
        "errors": state["errors"],
        "completed_sections": state.get("completed_sections", []),
        "outline": state.get("outline", []),
        "final_document": state.get("final_document", ""),
        "research_results": serializable_results,
        "user_requirements": state.get("user_requirements", {})
    }


def calculate_progress(state: AgentState) -> float:
    """Calculate overall progress percentage"""
    phase_weights = {
        "gathering_requirements": 0.05,
        "planning": 0.10,
        "researching": 0.15,
        "outlining": 0.20,
        "writing": 0.70,
        "editing": 0.85,
        "quality_check": 0.95,
        "finalizing": 0.99,
        "completed": 1.00
    }
    
    base_progress = phase_weights.get(state["current_phase"], 0)
    
    # If in writing phase, add granular progress
    if state["current_phase"] == "writing":
        if state["sections_to_write"]:
            sections_progress = len(state["completed_sections"]) / len(state["sections_to_write"])
            return 0.20 + (sections_progress * 0.50)  # 20% + up to 50%
        return 0.20
    
    return base_progress
