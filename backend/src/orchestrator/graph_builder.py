"""
LangGraph Orchestrator
Manages the entire document generation workflow using stateful graph
"""
from typing import Dict, List, Literal
from langgraph.graph import StateGraph, END
from orchestrator.state import AgentState, create_initial_state
from datetime import datetime
from agents.planner_agent import get_planner_agent
from agents.research_agent import get_research_agent
from agents.writer_agent import get_writer_agent
from services.export_service import get_export_service
from loguru import logger


class DocumentOrchestrator:
    """
    Orchestrates the document generation workflow using LangGraph
    """
    
    def __init__(self):
        self.planner = get_planner_agent()
        self.researcher = get_research_agent()
        self.writer = get_writer_agent()
        self.exporter = get_export_service()
        
        # Build the graph
        self.graph = self._build_graph()
        self.compiled_graph = self.graph.compile()
    
    def _build_graph(self) -> StateGraph:
        """Build the LangGraph workflow"""
        
        # Create graph with AgentState
        workflow = StateGraph(AgentState)
        
        # Add nodes (agents)
        workflow.add_node("gather_requirements", self._gather_requirements)
        workflow.add_node("research", self._research_node)
        workflow.add_node("plan", self._plan_node)
        workflow.add_node("write_sections", self._write_sections_node)
        workflow.add_node("finalize", self._finalize_node)
        workflow.add_node("wait_for_approval", self._wait_for_approval)
        
        # Define edges (workflow)
        workflow.set_entry_point("gather_requirements")
        
        # Conditional routing
        workflow.add_conditional_edges(
            "gather_requirements",
            self._route_from_requirements,
            {
                "research": "research",
                "wait": "wait_for_approval"
            }
        )
        
        workflow.add_edge("research", "plan")
        
        workflow.add_conditional_edges(
            "plan",
            self._route_from_planning,
            {
                "wait": "wait_for_approval",
                "write": "write_sections"
            }
        )
        
        workflow.add_conditional_edges(
            "write_sections",
            self._route_from_writing,
            {
                "continue": "write_sections",
                "wait": "wait_for_approval",
                "finalize": "finalize"
            }
        )
        
        workflow.add_conditional_edges(
            "wait_for_approval",
            self._route_from_approval,
            {
                "research": "research",
                "plan": "plan",
                "write": "write_sections",
                "finalize": "finalize",
                "wait": "wait_for_approval"
            }
        )
        
        workflow.add_edge("finalize", END)
        
        return workflow
    
    # Node Functions
    async def _gather_requirements(self, state: AgentState) -> AgentState:
        """Initial requirements gathering"""
        logger.info("Phase: Gathering requirements")
        
        req = state["user_requirements"]
        
        # If we have conversation history, try to extract requirements
        if state["conversation_history"]:
            prompt = f"""Extract requirements for a document about '{req['topic']}' based on the conversation history.
            
            Conversation:
            {chr(10).join([f"{m['role']}: {m['content']}" for m in state['conversation_history']])}
            
            Extract the following JSON (return ONLY JSON):
            {{
                "document_type": "type if mentioned else null",
                "target_audience": "audience if mentioned else null",
                "target_pages": number if mentioned else null
            }}
            """
            
            try:
                response = await self.researcher.llm.chat(
                    messages=[{"role": "user", "content": prompt}],
                    use_fast_model=True,
                    temperature=0.0
                )
                
                # Parse JSON (naive parsing)
                import json
                try:
                    # Find JSON block
                    start = response.find("{")
                    end = response.rfind("}") + 1
                    if start >= 0 and end > start:
                        extracted = json.loads(response[start:end])
                        
                        # Update requirements if found
                        if extracted.get("document_type"): req["document_type"] = extracted["document_type"]
                        if extracted.get("target_audience"): req["target_audience"] = extracted["target_audience"]
                        if extracted.get("target_pages"): req["target_pages"] = int(extracted["target_pages"])
                except Exception as e:
                    logger.warning(f"Failed to parse requirements JSON: {e}")
                    
            except Exception as e:
                logger.warning(f"Failed to extract requirements: {e}")

        missing_fields = []
        if not req.get("document_type"): missing_fields.append("document type (e.g., report, article, whitepaper)")
        if not req.get("target_audience"): missing_fields.append("target audience")
        
        if missing_fields:
            # Generate a question to ask the user
            prompt = f"""The user wants to write a document about '{req['topic']}'.
            I need to know the following missing information: {', '.join(missing_fields)}.
            
            Generate a polite, single question asking for this information.
            """
            
            try:
                question = await self.researcher.llm.chat(
                    messages=[{"role": "user", "content": prompt}],
                    use_fast_model=True
                )
            except Exception:
                question = f"Could you please specify the {missing_fields[0]}?"
            
            # Check if we already asked this (avoid loop)
            last_message = state["conversation_history"][-1]["content"] if state["conversation_history"] else ""
            if question not in last_message:
                state["conversation_history"].append({
                    "role": "assistant",
                    "content": question,
                    "timestamp": datetime.now().isoformat()
                })
            
            # We are waiting for user input
            state["pending_user_approval"] = "requirements"
            
        return state
    
    async def _research_node(self, state: AgentState) -> AgentState:
        """Research phase"""
        if state.get("knowledge_base_ready"):
            logger.info("Research already completed, skipping.")
            return state
            
        logger.info("Phase: Research")
        return await self.researcher.conduct_research(state)
    
    async def _plan_node(self, state: AgentState) -> AgentState:
        """Planning/outline phase"""
        if state.get("outline_approved") and state.get("outline"):
            logger.info("Outline already approved, skipping.")
            return state
            
        logger.info("Phase: Planning")
        return await self.planner.create_outline(state)
    
    async def _write_sections_node(self, state: AgentState) -> AgentState:
        """Write document sections"""
        logger.info("Phase: Writing")
        
        if not state["sections_to_write"]:
            # Initialize sections list, excluding already completed ones

            # Safely get IDs
            current_completed = []
            for s in state.get("completed_sections", []):
                if isinstance(s, dict):
                    current_completed.append(s.get("section_id"))
                else:
                    current_completed.append(s.section_id)
            
            completed_set = set(current_completed)
            
            state["sections_to_write"] = [
                s["section_id"] for s in state["outline"]
                if s["section_id"] not in completed_set
            ]
        
        # Write next section
        if state["sections_to_write"]:
            next_section = state["sections_to_write"][0]
            state = await self.writer.write_section(state, next_section)
        
        return state
    
    async def _finalize_node(self, state: AgentState) -> AgentState:
        """Finalize document"""
        logger.info("Phase: Finalizing")
        
        # Combine all sections
        full_doc = "\n\n---\n\n".join([
            s["content"] for s in state["completed_sections"]
        ])
        
        state["final_document"] = full_doc
        state["current_phase"] = "completed"
        state["end_time"] = datetime.now()
        
        # Export
        self.exporter.export_to_docx(
            state["completed_sections"],
            state["user_requirements"]
        )
        self.exporter.export_to_pdf(
            state["completed_sections"],
            state["user_requirements"]
        )
        
        state["conversation_history"].append({
            "role": "assistant",
            "content": "🎉 **Document Complete!**\n\nYour document is ready for download.",
            "timestamp": datetime.now().isoformat()
        })
        
        return state
    
    async def _wait_for_approval(self, state: AgentState) -> AgentState:
        """Wait for user approval"""
        # This state pauses execution until user provides input
        return state
    
    # Routing Functions
    def _route_from_requirements(
        self,
        state: AgentState
    ) -> Literal["research", "wait"]:
        """Route after requirements gathering"""
        req = state["user_requirements"]
        
        if all([
            req.get("document_type"),
            req.get("target_audience"),
            req.get("target_pages")
        ]):
            return "research"
        return "wait"
    
    def _route_from_planning(
        self,
        state: AgentState
    ) -> Literal["wait", "write"]:
        """Route after planning"""
        if state["outline_approved"]:
            return "write"
        return "wait"
    
    def _route_from_writing(
        self,
        state: AgentState
    ) -> Literal["continue", "wait", "finalize"]:
        """Route during writing phase"""
        if state["pending_user_approval"]:
            return "wait"
        
        if state["sections_to_write"]:
            return "continue"
        
        return "finalize"
    
    def _route_from_approval(
        self,
        state: AgentState
    ) -> Literal["research", "plan", "write", "finalize", "wait"]:
        """Route after user approval"""
        approval_type = state.get("pending_user_approval", "")
        
        if "outline" in approval_type and state["outline_approved"]:
            return "write"
        elif "section" in approval_type:
            # Section approved, continue writing
            return "write"
        
        return "wait"
    
    async def run(self, topic: str) -> AgentState:
        """
        Run the complete workflow
        
        Args:
            topic: Document topic
            
        Returns:
            Final state
        """
        initial_state = create_initial_state(topic)
        final_state = await self.compiled_graph.ainvoke(initial_state)
        return final_state


# Singleton
_orchestrator = None

def get_orchestrator() -> DocumentOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = DocumentOrchestrator()
    return _orchestrator
