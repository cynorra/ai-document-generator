"""
Planner Agent
Creates document outline and structure
"""
from typing import Dict, List
from orchestrator.state import AgentState, OutlineSection
from services.llm_service import get_llm_service
from loguru import logger
import json
from datetime import datetime
from config import settings


class PlannerAgent:
    """
    Agent responsible for creating document outline and structure
    """
    
    def __init__(self):
        self.llm = get_llm_service()
        
        self.system_prompt = """You are an expert document architect and planner.
Your job is to create comprehensive, well-structured outlines for documents.

Guidelines:
- Create logical, hierarchical structure
- Estimate realistic page counts for each section
- Include relevant subsections and keywords
- Ensure comprehensive coverage of the topic
- Adapt to document type (academic, business, technical)
- Consider target audience and technical level

Output ONLY valid JSON matching this structure:
{
  "sections": [
    {
      "section_id": "unique_id",
      "title": "Section Title",
      "description": "What this section covers",
      "estimated_pages": 5,
      "subsections": ["subsection1", "subsection2"],
      "keywords": ["keyword1", "keyword2"]
    }
  ],
  "total_estimated_pages": 30,
  "document_flow": "Brief description of document narrative"
}"""
    
    def _clean_json_response(self, response: str) -> str:
        """Clean LLM response to ensure valid JSON"""
        cleaned = response.strip()
        # Remove markdown code blocks
        if "```" in cleaned:
            # Try to find JSON start and end
            start = cleaned.find("{")
            end = cleaned.rfind("}") + 1
            if start >= 0 and end > start:
                return cleaned[start:end]
        return cleaned

    async def create_outline(self, state: AgentState) -> AgentState:
        """
        Create document outline based on user requirements
        
        Args:
            state: Current agent state
            
        Returns:
            Updated state with outline
        """
        logger.info("Planner Agent: Creating document outline")
        
        req = state["user_requirements"]
        
        # Build prompt
        prompt = f"""Create a comprehensive document outline for:

Topic: {req['topic']}
Document Type: {req.get('document_type', 'professional document')}
Target Audience: {req.get('target_audience', 'general')}
Technical Level: {req.get('technical_level', 'intermediate')}
Target Pages: {req.get('target_pages', settings.default_pages)}
Focus Areas: {', '.join(req.get('focus_areas', [])) if req.get('focus_areas') else 'comprehensive coverage'}

Create a detailed outline that:
1. Covers all important aspects of the topic
2. Has logical flow and progression
3. Includes introduction and conclusion
4. Breaks down into {req.get('target_pages', 30) // 5} main sections
5. Each section has subsections and keywords

Remember: Output ONLY valid JSON, no additional text."""

        try:
            # Generate outline
            response = await self.llm.chat(
                messages=[{"role": "user", "content": prompt}],
                system_prompt=self.system_prompt,
                temperature=0.7,
                max_tokens=2048
            )
            
            # Parse JSON
            response = self._clean_json_response(response)
            outline_data = json.loads(response)
            
            # Convert to OutlineSection objects
            sections = []
            for i, section_data in enumerate(outline_data["sections"]):
                sections.append(OutlineSection(
                    section_id=f"section_{i+1}",
                    title=section_data["title"],
                    description=section_data["description"],
                    estimated_pages=section_data.get("estimated_pages", 3),
                    subsections=section_data.get("subsections", []),
                    keywords=section_data.get("keywords", [])
                ))
            
            # Update state
            state["outline"] = sections
            state["current_phase"] = "outlining"
            state["pending_user_approval"] = "outline"
            
            # Create agent message for UI
            state["agent_messages"].append({
                "agent": "planner",
                "type": "outline_created",
                "data": {
                    "sections": sections,
                    "total_pages": outline_data.get("total_estimated_pages", 30),
                    "flow": outline_data.get("document_flow", "")
                }
            })
            
            logger.success(f"Created outline with {len(sections)} sections")
            
            # Add to conversation
            state["conversation_history"].append({
                "role": "assistant",
                "content": self._format_outline_for_display(sections, outline_data),
                "timestamp": datetime.now().isoformat()
            })
            
            return state
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse outline JSON: {e}")
            logger.error(f"Response was: {response}")
            state["errors"].append(f"Outline generation failed: Invalid JSON")
            return state
            
        except Exception as e:
            logger.error(f"Outline creation failed: {e}")
            error_msg = f"❌ **Error:** Outline creation failed: {str(e)}"
            state["errors"].append(error_msg)
            state["conversation_history"].append({
                "role": "assistant",
                "content": error_msg,
                "timestamp": datetime.now().isoformat()
            })
            return state
    
    def _format_outline_for_display(
        self,
        sections: List[OutlineSection],
        outline_data: Dict
    ) -> str:
        """Format outline for chat display"""
        
        output = f"📋 **Document Outline Created**\n\n"
        output += f"*{outline_data.get('document_flow', '')}*\n\n"
        output += f"**Total Estimated Pages:** {outline_data.get('total_estimated_pages', 'N/A')}\n\n"
        
        for i, section in enumerate(sections, 1):
            output += f"### {i}. {section['title']} ({section['estimated_pages']} pages)\n"
            output += f"*{section['description']}*\n"
            
            if section.get('subsections'):
                output += f"**Subsections:** {', '.join(section['subsections'])}\n"
            
            output += "\n"
        
        output += "\n**Do you approve this outline?**\n"
        output += "Reply with:\n"
        output += "- 'yes' or 'approve' to proceed\n"
        output += "- 'revise' with changes you'd like\n"
        
        return output
    
    async def revise_outline(
        self,
        state: AgentState,
        feedback: str
    ) -> AgentState:
        """
        Revise outline based on user feedback
        
        Args:
            state: Current state
            feedback: User feedback
            
        Returns:
            Updated state with revised outline
        """
        logger.info(f"Revising outline based on feedback: {feedback[:100]}")
        
        current_outline = state["outline"]
        req = state["user_requirements"]
        
        prompt = f"""Revise the following document outline based on user feedback.

Current Outline:
{json.dumps([dict(s) for s in current_outline], indent=2)}

User Feedback:
{feedback}

Original Requirements:
Topic: {req['topic']}
Target Pages: {req.get('target_pages', 30)}

Create a REVISED outline that addresses the feedback.
Output ONLY valid JSON in the same format."""

        try:
            response = await self.llm.chat(
                messages=[{"role": "user", "content": prompt}],
                system_prompt=self.system_prompt,
                temperature=0.7
            )
            
            response = self._clean_json_response(response)
            outline_data = json.loads(response)
            
            # Convert to OutlineSection objects
            sections = []
            for i, section_data in enumerate(outline_data["sections"]):
                sections.append(OutlineSection(
                    section_id=f"section_{i+1}",
                    title=section_data["title"],
                    description=section_data["description"],
                    estimated_pages=section_data.get("estimated_pages", 3),
                    subsections=section_data.get("subsections", []),
                    keywords=section_data.get("keywords", [])
                ))
            
            state["outline"] = sections
            state["pending_user_approval"] = "outline"
            state["revision_count"] += 1
            
            state["conversation_history"].append({
                "role": "assistant",
                "content": f"I've revised the outline based on your feedback:\n\n{self._format_outline_for_display(sections, outline_data)}",
                "timestamp": datetime.now().isoformat()
            })
            
            logger.success("Outline revised successfully")
            return state
            
        except Exception as e:
            logger.error(f"Outline revision failed: {e}")
            state["errors"].append(f"Outline revision failed: {str(e)}")
            return state


# Singleton
_planner_agent: 'PlannerAgent' = None

def get_planner_agent() -> PlannerAgent:
    global _planner_agent
    if _planner_agent is None:
        _planner_agent = PlannerAgent()
    return _planner_agent
