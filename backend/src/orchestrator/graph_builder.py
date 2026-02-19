"""
LangGraph Orchestrator
Stateleri iceren Graph kullanarak tüm belge oluşturmayı yönetir. Node ve workflow yonetimi burada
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
    def __init__(self):
        self.planner = get_planner_agent()
        self.researcher = get_research_agent()
        self.writer = get_writer_agent()
        self.exporter = get_export_service()
        
        self.graph = self.build_graph()
        self.compiled_graph = self.graph.compile()
    
    def build_graph(self) -> StateGraph:
        
        workflow = StateGraph(AgentState)
        
        # Node ekleme
        # Her node bir Python fonksiyonu. State'i alır, işler, geri döndürür.
        workflow.add_node("gather_requirements", self.gather_requirements)
        workflow.add_node("research", self.perform_research)
        workflow.add_node("plan", self.create_plan)
        workflow.add_node("write_sections", self.write_sections)
        workflow.add_node("finalize", self.finalize_document)
        workflow.add_node("wait_for_approval", self.wait_for_approval)
        
        workflow.set_entry_point("gather_requirements") # Her zaman buradan başla
        
        # Conditional routing
        workflow.add_conditional_edges(
            "gather_requirements", # Bu node'dan çıkınca
            self.route_from_requirements, # Bu fonksiyonu çalıştır
            {
                "research": "research", # Fonksiyon "research" derse → research node'a
                "wait": "wait_for_approval" # Fonksiyon "wait" derse → bekleme node'a
            }
        )
        
        workflow.add_edge("research", "plan") # Araştırmadan sonra HER ZAMAN planlama
        
        workflow.add_conditional_edges(
            "plan",
            self.route_from_planning,
            {
                "wait": "wait_for_approval",
                "write": "write_sections"
            }
        )
        
        workflow.add_conditional_edges(
            "write_sections",
            self.route_from_writing,
            {
                "continue": "write_sections",
                "wait": "wait_for_approval",
                "finalize": "finalize"
            }
        )
        
        workflow.add_conditional_edges(
            "wait_for_approval",
            self.route_from_approval,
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
    
    # Node Fonksiyonları
    async def gather_requirements(self, state: AgentState) -> AgentState:
        """Kullanicidan baslangic icin gerekli bilgileri toplar"""
        logger.info("Phase: Gathering requirements")
        
        req = state["user_requirements"]
        
        # Limit context to last 2 messages for extraction to avoid noise from large pasted content
        history_context = state['conversation_history'][-2:] if state["conversation_history"] else []
        
        if history_context:
            prompt = f"""Extract requirements for a document about '{req['topic']}'.
            
            Recent Conversation:
            {chr(10).join([f"{m['role']}: {m['content'][:500]}" for m in history_context])} 
            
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
                logger.info(f"Extraction response: {response}")
                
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

        # DEFAULTING LOGIC - If still missing, default them to prevent stalling
        if not req.get("document_type"): 
             logger.info("Defaulting document_type to 'Report'")
             req["document_type"] = "Report"
             
        if not req.get("target_audience"): 
             logger.info("Defaulting target_audience to 'General Audience'")
             req["target_audience"] = "General Audience"

        # Target pages is optional now, set default if missing
        if not req.get("target_pages"):
             req["target_pages"] = 3 # Default
             logger.info("Defaulting target_pages to 3")
             
        missing_fields = [] # Should be empty now
        # Safety check anyway
        if not req.get("document_type"): missing_fields.append("document type")
        
        if missing_fields: # eksik bilgi varsa kullaniciya sor
            logger.info(f"Missing fields: {missing_fields}")
            prompt = f"""The user wants to write a document about '{req['topic']}'.
            I need to know the following missing information: {', '.join(missing_fields)}.
            
            HISTORY:
            {chr(10).join([f"{m['role']}: {m['content']}" for m in state['conversation_history'][-3:]])}

            TASK: Generate ONE polite question asking ONLY for this missing information.
            DO NOT write the document.
            DO NOT provide examples.
            JUST ask the question.
            """
            
            try:
                question = await self.researcher.llm.chat(
                    messages=[{"role": "user", "content": prompt}],
                    use_fast_model=True
                )
            except Exception:
                question = f"Could you please specify the {missing_fields[0]}?"
            
            # Onceden sormusmuyduk loopu onlemek icin.
            last_message = state["conversation_history"][-1]["content"] if state["conversation_history"] else ""
            if question not in last_message:
                state["conversation_history"].append({
                    "role": "assistant",
                    "content": question,
                    "timestamp": datetime.now().isoformat()
                })
                # Send to websocket directly to be responsive
                # Note: main.py handles sending state update, but pushing a thought might be good?
                # Rely on state update.
            
            # Kullanicidan giris bekliyoruz.
            state["pending_user_approval"] = "requirements"
        else:
            # Eksik yok, pendingi temizle!
            logger.info("All requirements gathered.")
            state["pending_user_approval"] = None
            
        return state
    
    async def perform_research(self, state: AgentState) -> AgentState:
        """Tavilyla arastirma"""
        if state.get("knowledge_base_ready"):
            logger.info("Research already completed, skipping.")
            return state
            
        logger.info("Phase: Research")
        return await self.researcher.conduct_research(state)
    
    async def create_plan(self, state: AgentState) -> AgentState:
        """Planlama/outline kısmı, onay kontrolu"""
        if state.get("outline_approved") and state.get("outline"):
            logger.info("Outline already approved, skipping.")
            return state
            
        logger.info("Phase: Planning")
        return await self.planner.create_outline(state)
    
    async def write_sections(self, state: AgentState) -> AgentState:
        """Sectioni yazma kismi
        Her çalıştığında sadece BİR bölüm yazar. Sonra routing fonksiyonu karar verir: "daha var mı, devam et mi, yoksa bitir mi?"
        """
        logger.info("Phase: Writing")
        
        if not state["sections_to_write"]:
            # İlk kez çalışıyorsa, yazılacak bölüm listesini oluştur

            # Section ID'leri alip tamamlanmis olanlari cikart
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
        
        # Listedeki İLK bölümü yaz
        if state["sections_to_write"]:
            next_section = state["sections_to_write"][0]
            state = await self.writer.write_section(state, next_section)
        
        return state
    
    async def finalize_document(self, state: AgentState) -> AgentState:
        """ Tüm bölümleri birleştirme ve finalize etme kismi"""
        logger.info("Phase: Finalizing")
        
        full_doc = "\n\n---\n\n".join([
            s["content"] for s in state["completed_sections"]
        ])
        
        state["final_document"] = full_doc
        state["current_phase"] = "completed"
        state["end_time"] = datetime.now()
        
        # Export islemleri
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
            "content": "Document Complete! \n\nYour document is ready for download.",
            "timestamp": datetime.now().isoformat()
        })
        
        return state
    
    async def wait_for_approval(self, state: AgentState) -> AgentState:
        # onay kontrolu ayrica kisa sureli durdurma
        return state
    
    # Routing Fonksiyonlari
    def route_from_requirements(
        self,
        state: AgentState
    ) -> Literal["research", "wait"]:
        req = state["user_requirements"]
        
        if all([
            req.get("document_type"),
            req.get("target_audience"),
            req.get("document_type"),
            req.get("target_audience")
            # req.get("target_pages") # Removed from mandatory check
        ]):
            return "research" # hepsi tamamsa researcha gec
        return "wait" # eksik bilgi varsa durdur
    
    def route_from_planning(
        self,
        state: AgentState
    ) -> Literal["wait", "write"]:
        if state["outline_approved"]:
            return "write" # Outline onaylandı → yazmaya başla
        return "wait"
    
    def route_from_writing(
        self,
        state: AgentState
    ) -> Literal["continue", "wait", "finalize"]:
        if state["pending_user_approval"]:
            return "wait"
        
        if state["sections_to_write"]:
            return "continue"
        
        return "finalize"
    
    def route_from_approval(
        self,
        state: AgentState
    ) -> Literal["research", "plan", "write", "finalize", "wait"]:
        approval_type = state.get("pending_user_approval") or ""
        
        if "outline" in approval_type and state.get("outline_approved"):
            return "write"
        elif "section" in approval_type:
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


_orchestrator = None

def get_orchestrator() -> DocumentOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = DocumentOrchestrator()
    return _orchestrator
