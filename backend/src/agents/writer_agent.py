"""
Writer Agent
Her bölümü RAG'dan aldigi kaynaklarla LLM ile destekleyerek yazar.
"""
from typing import Dict, List, Optional
from orchestrator.state import AgentState, DocumentSection
from services.llm_service import get_llm_service
from services.rag_service import get_rag_service
from loguru import logger
from datetime import datetime


class WriterAgent:
    """
    Agent responsible for writing document sections with RAG-augmented generation
    """
    
    def __init__(self):
        self.llm = get_llm_service()
        self.rag = get_rag_service()
        
        self.system_prompts = {
            "academic": """You are an expert academic writer. Write clear, well-researched content with:
- Formal academic tone
- Proper citations and references
- Logical structure and flow
- Evidence-based arguments
- Technical accuracy""",
            
            "business": """You are an expert business writer. Write professional content with:
- Clear, concise language
- Action-oriented focus
- Data-driven insights
- Practical applications
- Executive-friendly format""",
            
            "technical": """You are an expert technical writer. Write precise documentation with:
- Technical accuracy
- Clear explanations
- Step-by-step breakdowns
- Examples and diagrams
- Industry best practices""",
            
            "default": """You are an expert professional writer. Write high-quality content with:
- Clear, engaging prose
- Well-organized structure
- Evidence-based information
- Appropriate tone for audience
- Comprehensive coverage"""
        }
    
    async def write_section(
        self,
        state: AgentState,
        section_id: str
    ) -> AgentState:
        """
        Write a complete section of the document
        
        Args:
            state: Current agent state
            section_id: ID of section to write
            
        Returns:
            Updated state with written section
        """
        # Outlinedan bu bolumun (yazilacak bolumun) bilgilerini al
        section_outline = next(
            (s for s in state["outline"] if s["section_id"] == section_id),
            None
        )
        
        if not section_outline:
            logger.error(f"Section {section_id} not found in outline")
            state["errors"].append(f"Section {section_id} not found")
            return state
        
        logger.info(f"Writing section: {section_outline['title']}")
        
        state["current_phase"] = "writing"
        state["current_section"] = section_id
        
        # Kullaniciyi bilgilendirme
        state["conversation_history"].append({
            "role": "assistant",
            "content": f" Writing section: **{section_outline['title']}**\n\n"
                      f"Target: ~{section_outline['estimated_pages']} pages",
            "timestamp": datetime.now().isoformat()
        })
        
        # RAG'dan bu bolum icin kaynaklari al
        context_data = await self.get_context_for_section(section_outline)
        
        # Dokumani uret
        content = await self.create_section_content(
            state=state,
            section=section_outline,
            context=context_data["context"],
            sources=context_data["sources"]
        )
        
        # ortalam 500 kelime her sayfa icin
        word_count = len(content.split())
        
        # DocumentSection alani
        doc_section = DocumentSection(
            section_id=section_id,
            title=section_outline["title"],
            content=content,
            word_count=word_count,
            sources=[
                {
                    "number": s.get("number"),
                    "title": s.get("title", "Unknown Source"),
                    "url": s.get("url", "")
                } 
                for s in context_data["sources"]
            ],
            quality_score=0.0,  # Quality Agent gelistirirsem content kalitesi icin suanlik temp
            approved=False
        )
        
        # ekleme veya update
        # section varsa duplicate olmamasi icin update
        existing_idx = -1
        for i, s in enumerate(state["completed_sections"]):
            # burasi ai, dict veya object olabilir diye kontrol ediyor
            s_id = s.get("section_id") if isinstance(s, dict) else s.section_id
            if s_id == section_id:
                existing_idx = i
                break
        
        if existing_idx >= 0:
            state["completed_sections"][existing_idx] = doc_section
        else:
            state["completed_sections"].append(doc_section)
        
        # pendingden kaldir
        if section_id in state["sections_to_write"]:
            state["sections_to_write"].remove(section_id)
        
        # onay icin hazirla
        state["pending_user_approval"] = f"section_{section_id}"
        
        # display icin format
        display_content = self.format_section_display(
            doc_section,
            context_data["sources"]
        )
        
        state["conversation_history"].append({
            "role": "assistant",
            "content": display_content,
            "timestamp": datetime.now().isoformat()
        })
        
        state["agent_messages"].append({
            "agent": "writer",
            "type": "section_completed",
            "data": {
                "section_id": section_id,
                "title": section_outline["title"],
                "word_count": word_count,
                "sources_count": len(context_data["sources"])
            }
        })
        
        logger.success(f"Section '{section_outline['title']}' completed: {word_count} words")
        
        return state
    
    async def get_context_for_section(self, section: Dict) -> Dict:
        """
        Retrieve relevant context for section from RAG
        
        Args:
            section: Section outline
            
        Returns:
            Dict with context and sources
        """
        # query olusturma
        query_parts = [
            section["title"],
            section["description"],
            *section.get("keywords", [])
        ]
        query = " ".join(query_parts)
        
        # ragden dondur
        context_data = await self.rag.get_context_for_query(
            query=query,
            top_k=10,  # More context for writing
            include_sources=True
        )
        
        logger.info(f"Retrieved {context_data['total_retrieved']} sources for section")
        
        return context_data
    
    async def create_section_content(
        self,
        state: AgentState,
        section: Dict,
        context: str,
        sources: List[Dict]
    ) -> str:
        """
        Generate section content using LLM with RAG context
        
        Args:
            state: Current state
            section: Section outline
            context: Retrieved context from RAG
            sources: Source information
            
        Returns:
            Generated section content
        """
        req = state["user_requirements"]
        
        # Prevent repetition: Get titles of previously completed sections
        completed_titles = []
        for s in state.get("completed_sections", []):
            t = None
            if isinstance(s, dict):
                t = s.get("title")
            else:
                t = getattr(s, "title", None)
            
            if t and t != section["title"]:
                completed_titles.append(t)
        
        previous_context = ""
        if completed_titles:
            previous_context = "\nPREVIOUSLY WRITTEN SECTIONS (Do NOT repeat content from these):\n" + "\n".join([f"- {str(t)}" for t in completed_titles])
        
        # dokuman tipine gore prompt secme
        doc_type = req.get("document_type", "default")
        system_prompt = self.system_prompts.get(doc_type, self.system_prompts["default"])
        
        # ortalam 500 kelime sayfa icin
        target_words = section["estimated_pages"] * 500
        
        # gen promptu
        prompt = f"""Write a comprehensive section for a document about: {req['topic']}

SECTION DETAILS:
Title: {section['title']}
Description: {section['description']}
Target Length: ~{target_words} words ({section['estimated_pages']} pages)
Subsections to cover: {', '.join(section.get('subsections', []))}

AUDIENCE & STYLE:
Target Audience: {req.get('target_audience', 'general professionals')}
Technical Level: {req.get('technical_level', 'intermediate')}
Tone: {req.get('tone', 'professional')}

RESEARCH CONTEXT:
{context}
{previous_context}

INSTRUCTIONS:
1. Write a complete, standalone section (avoid repeating details from PREVIOUSLY WRITTEN SECTIONS)
2. Include all subsections mentioned
3. Use information from the research context
4. Cite sources strictly using IEEE format (e.g., [1], [2]) corresponding to the index numbers in the RESEARCH CONTEXT.
   - CORRECT: "The study shows [1]." or "As shown in [1], results vary."
   - INCORRECT: "As Source [1] notes", "As [Source 1] notes", "Ref [1]", "According to Source 1".
   - NEVER use the word "Source" before the bracket or inside the bracket.
   - Treat the citation marker [x] as a noun if necessary (e.g. "As [1] demonstrates..."), but prefer placing it at the end of the sentence.
5. Do NOT include the "References" or "Sources" list at the end of the section content. Only the text.
6. Maintain consistent tone and style
6. Use markdown formatting (headers, lists, bold, etc.)
7. Include examples and explanations
8. Aim for {target_words} words

Write the section now. Start with the section title as ## Header."""

        try:
            content = await self.llm.chat(
                messages=[{"role": "user", "content": prompt}],
                system_prompt=system_prompt,
                temperature=0.7,
                max_tokens=4096
            )
            
            # kaynaklar meta verilerde saklanir, content textine eklenmez
            return content
            
        except Exception as e:
            logger.error(f"Content generation failed: {e}")
            raise
    
    def format_section_display(
        self,
        section: DocumentSection,
        sources: List[Dict]
    ) -> str:
        """Format section for chat display"""
        
        output = f"Section Completed: {section['title']}**\n\n"
        output += f" Stats:\n"
        output += f"- Word Count: {section['word_count']}\n"
        output += f"- Sources Used: {len(sources)}\n"
        
        if sources:
            output += "\n**Sources:**\n"
            for s in sources:
                num = s.get("number", "?")
                title = s.get("title", "Unknown")
                url = s.get("url", "#")
                output += f"[{num}] [{title}]({url})\n"
        
        output += "\n"
        output += f"**Preview:**\n\n"
        
        # ilk 200 karakteri goster
        preview = section['content'][:200]
        if len(section['content']) > 200:
             preview += "...\n\n*(Full section available in document view)*"
        
        output += preview + "\n\n"
        output += "**Please review the section in the editor.**\n\n"
        output += "Options:\n"
        output += "- 'approve' to continue to next section\n"
        output += "- 'revise [your feedback]' to improve this section\n"
        
        return output
    
    async def revise_section(
        self,
        state: AgentState,
        section_id: str,
        feedback: str
    ) -> AgentState:
        """
        Revise a section based on feedback
        
        Args:
            state: Current state
            section_id: Section to revise
            feedback: User feedback
            
        Returns:
            Updated state with revised section
        """
        logger.info(f"Revising section {section_id}: {feedback[:100]}")
        
        # bolumu bul
        section_idx = next(
            (i for i, s in enumerate(state["completed_sections"])
             if s["section_id"] == section_id),
            None
        )
        
        if section_idx is None:
            logger.error(f"Section {section_id} not found in completed sections")
            return state
        
        current_section = state["completed_sections"][section_idx]
        
        # guncel context al
        section_outline = next(
            s for s in state["outline"] if s["section_id"] == section_id
        )
        context_data = await self.get_context_for_section(section_outline)
        
        # duzeltme promptu
        prompt = f"""Revise this section based on user feedback.

CURRENT SECTION:
{current_section['content']}

USER FEEDBACK:
{feedback}

RESEARCH CONTEXT:
{context_data['context']}

Revise the section to address the feedback while maintaining quality and using the research context.
Ensure strict IEEE citation format (e.g. [1], [2]) and remove any "Source [x]" phrasing.
Keep the same approximate length and structure.

Output the COMPLETE revised section."""

        try:
            req = state["user_requirements"]
            doc_type = req.get("document_type", "default")
            system_prompt = self.system_prompts.get(doc_type, self.system_prompts["default"])
            
            revised_content = await self.llm.chat(
                messages=[{"role": "user", "content": prompt}],
                system_prompt=system_prompt,
                temperature=0.7,
                max_tokens=4096
            )
            
            # duzeltilen bolumu kaydet
            word_count = len(revised_content.split())
            
            revised_section = DocumentSection(
                section_id=section_id,
                title=current_section["title"],
                content=revised_content,
                word_count=word_count,
                sources=current_section["sources"],
                quality_score=0.0,
                approved=False
            )
            
            state["completed_sections"][section_idx] = revised_section
            state["revision_count"] += 1
            state["pending_user_approval"] = f"section_{section_id}"
            
            state["conversation_history"].append({
                "role": "assistant",
                "content": f"Section revised!\n\n{self.format_section_display(revised_section, context_data['sources'])}",
                "timestamp": datetime.now().isoformat()
            })
            
            logger.success("Section revised successfully")
            return state
            
        except Exception as e:
            logger.error(f"Section revision failed: {e}")
            state["errors"].append(f"Section revision failed: {str(e)}")
            return state

_writer_agent: 'WriterAgent' = None

def get_writer_agent() -> WriterAgent:
    global _writer_agent
    if _writer_agent is None:
        _writer_agent = WriterAgent()
    return _writer_agent
