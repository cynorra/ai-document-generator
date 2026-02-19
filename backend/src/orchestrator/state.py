"""
LangGraph State Management
Belge olustururkan state yapisini tanimlamak icin.
State machine ana kalp
"""
from typing import TypedDict, List, Dict, Optional, Literal
from datetime import datetime


class ResearchResult(TypedDict):
    """Tekli arama"""
    title: str # kaynak basligi
    url: str # kaynak url
    content: str # kaynak icerik
    relevance_score: float # alaka skoru
    timestamp: datetime # ne zaman bulundu


class OutlineSection(TypedDict):
    """ Belgelerdeki Outline kısmı """
    section_id: str # section_1 gibi uniq id
    title: str
    description: str
    estimated_pages: int # tahmini sayfa sayisi
    subsections: List[str] # alt bolumler listei
    keywords: List[str] # anahtar kelimeler


class DocumentSection(TypedDict):
    """Uretilen documentin section kismi"""
    section_id: str
    title: str
    content: str # yazilmis icerik
    word_count: int
    sources: List[Dict]
    quality_score: float 
    approved: bool # onaylandi mi ? Kullanıcı approved yapıyor mu ?


class UserRequirements(TypedDict):
    """Kullanicidan aldigimiz requirements"""
    topic: str
    document_type: Optional[str]  # academic, business, technical
    target_audience: Optional[str]
    technical_level: Optional[str]  # beginner, intermediate, advanced
    target_pages: Optional[int]
    focus_areas: Optional[List[str]]
    tone: Optional[str]  # formal, casual, technical gibi
    additional_notes: Optional[str]


class AgentState(TypedDict):
    """
    Dokuman uretimi icin Main state
    
    LangGraph'daki tum agentlar bu state'ten gecer. State Machine Mantigi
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
    user_requirements: UserRequirements # Ne isteniyor
    conversation_history: List[Dict[str, str]] # Tüm mesajlar, sohbetler ve dokumanlar
    pending_user_approval: Optional[str] # Neyin onayı bekleniyor
    
    # Planning Phase
    outline: Optional[List[OutlineSection]] # Doküman taslağı
    outline_approved: bool # Taslak onaylandı mı
    
    # Research Phase
    research_queries: List[str] # Yapılan arama sorguları
    research_results: List[ResearchResult] # Yapılan arama sonuçları 
    knowledge_base_ready: bool # Bilgi tabanı hazır mı
    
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
    """İlk asama bu fonksiyonla baslattim"""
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
    """progresslerin ortalama yuzdelikleri, agent state icin, tum asamalar icin onemli"""
    phase_weights = {
        "chat": 0.0,
        "gathering_requirements": 0.05,
        "requirements": 0.05, # Alias for gathering_requirements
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
    
    # State specific progress adjustments
    if state["current_phase"] in ["gathering_requirements", "requirements"]:
        req = state.get("user_requirements", {})
        filled = 0
        total = 2 # doc_type, audience
        if req.get("document_type"): filled += 1
        if req.get("target_audience"): filled += 1
        return 0.01 + (filled / total * 0.09) # 1% to 10%

    if state["current_phase"] == "researching":
        # Research queries progress
        total_queries = len(state.get("research_queries", []))
        results = len(state.get("research_results", []))
        if total_queries > 0:
            return 0.15 + (min(results, total_queries) / total_queries * 0.10) # 15% to 25%
        return 0.15

    # her state icin progress ekliyorum 
    if state["current_phase"] == "writing":
        if state["sections_to_write"]:
            sections_progress = len(state["completed_sections"]) / len(state["sections_to_write"])
            return 0.20 + (sections_progress * 0.50)  # 20% en fazla 50%
        return 0.20
    
    return base_progress
