"""
Writer Agent
Generates document content section by section using RAG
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
        # Find section in outline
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
        
        # Notify user
        state["conversation_history"].append({
            "role": "assistant",
            "content": f"✍️ Writing section: **{section_outline['title']}**\n\n"
                      f"Target: ~{section_outline['estimated_pages']} pages",
            "timestamp": datetime.now().isoformat()
        })
        
        # Retrieve relevant context from RAG
        context_data = await self._get_context_for_section(section_outline)
        
        # Generate content
        content = await self._generate_section_content(
            state=state,
            section=section_outline,
            context=context_data["context"],
            sources=context_data["sources"]
        )
        
        # Calculate word count (approx 500 words per page)
        word_count = len(content.split())
        
        # Create DocumentSection
        doc_section = DocumentSection(
            section_id=section_id,
            title=section_outline["title"],
            content=content,
            word_count=word_count,
            sources=[s["url"] for s in context_data["sources"]],
            quality_score=0.0,  # Will be assessed by QualityAgent
            approved=False
        )
        
        # Add or update in state
        # Check if section already exists to prevent duplicates
        existing_idx = -1
        for i, s in enumerate(state["completed_sections"]):
            # Handle potentially different types (dict vs object)
            s_id = s.get("section_id") if isinstance(s, dict) else s.section_id
            if s_id == section_id:
                existing_idx = i
                break
        
        if existing_idx >= 0:
            state["completed_sections"][existing_idx] = doc_section
        else:
            state["completed_sections"].append(doc_section)
        
        # Remove from pending
        if section_id in state["sections_to_write"]:
            state["sections_to_write"].remove(section_id)
        
        # Prepare for user approval
        state["pending_user_approval"] = f"section_{section_id}"
        
        # Format for display
        display_content = self._format_section_for_display(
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
    
    async def _get_context_for_section(self, section: Dict) -> Dict:
        """
        Retrieve relevant context for section from RAG
        
        Args:
            section: Section outline
            
        Returns:
            Dict with context and sources
        """
        # Build comprehensive query
        query_parts = [
            section["title"],
            section["description"],
            *section.get("keywords", [])
        ]
        query = " ".join(query_parts)
        
        # Retrieve from RAG
        context_data = await self.rag.get_context_for_query(
            query=query,
            top_k=10,  # More context for writing
            include_sources=True
        )
        
        logger.info(f"Retrieved {context_data['total_retrieved']} sources for section")
        
        return context_data
    
    async def _generate_section_content(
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
        
        # Select system prompt based on document type
        doc_type = req.get("document_type", "default")
        system_prompt = self.system_prompts.get(doc_type, self.system_prompts["default"])
        
        # Calculate target word count (approx 500 words per page)
        target_words = section["estimated_pages"] * 500
        
        # Build generation prompt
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

INSTRUCTIONS:
1. Write a complete, standalone section
2. Include all subsections mentioned
3. Use information from the research context
4. Cite sources strictly using `[i]` format (e.g., `[1]`, `[2]`) corresponding to the numbers in the RESEARCH CONTEXT
5. Maintain consistent tone and style
6. Use markdown formatting (headers, lists, bold, etc.)
7. Include examples and explanations
8. Aim for {target_words} words

Write the section now. Start with the section title as ## Header."""

        try:
            # Generate content
            content = await self.llm.chat(
                messages=[{"role": "user", "content": prompt}],
                system_prompt=system_prompt,
                temperature=0.7,
                max_tokens=4096
            )
            
            # Add sources section
            if sources:
                content += "\n\n### References for this section\n\n"
                for i, source in enumerate(sources[:10], 1):
                    content += f"{i}. [{source['title']}]({source['url']})\n"
            
            return content
            
        except Exception as e:
            logger.error(f"Content generation failed: {e}")
            raise
    
    def _format_section_for_display(
        self,
        section: DocumentSection,
        sources: List[Dict]
    ) -> str:
        """Format section for chat display"""
        
        output = f"✅ **Section Completed: {section['title']}**\n\n"
        output += f"📊 **Stats:**\n"
        output += f"- Word Count: {section['word_count']}\n"
        output += f"- Sources Used: {len(sources)}\n\n"
        output += f"**Preview:**\n\n"
        
        # Show first 500 characters
        preview = section['content'][:500]
        if len(section['content']) > 500:
            preview += "...\n\n*(Full section available in editor)*"
        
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
        
        # Find section
        section_idx = next(
            (i for i, s in enumerate(state["completed_sections"])
             if s["section_id"] == section_id),
            None
        )
        
        if section_idx is None:
            logger.error(f"Section {section_id} not found in completed sections")
            return state
        
        current_section = state["completed_sections"][section_idx]
        
        # Get fresh context
        section_outline = next(
            s for s in state["outline"] if s["section_id"] == section_id
        )
        context_data = await self._get_context_for_section(section_outline)
        
        # Revision prompt
        prompt = f"""Revise this section based on user feedback.

CURRENT SECTION:
{current_section['content']}

USER FEEDBACK:
{feedback}

RESEARCH CONTEXT:
{context_data['context']}

Revise the section to address the feedback while maintaining quality and using the research context.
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
            
            # Update section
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
                "content": f"✏️ Section revised!\n\n{self._format_section_for_display(revised_section, context_data['sources'])}",
                "timestamp": datetime.now().isoformat()
            })
            
            logger.success("Section revised successfully")
            return state
            
        except Exception as e:
            logger.error(f"Section revision failed: {e}")
            state["errors"].append(f"Section revision failed: {str(e)}")
            return state


# Singleton
_writer_agent: 'WriterAgent' = None

def get_writer_agent() -> WriterAgent:
    global _writer_agent
    if _writer_agent is None:
        _writer_agent = WriterAgent()
    return _writer_agent
