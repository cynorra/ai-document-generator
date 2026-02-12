"""
Research Agent
Conducts web research using Tavily and populates RAG system
"""
from typing import List, Dict
from orchestrator.state import AgentState, ResearchResult
from services.tavily_service import get_tavily_service
from services.rag_service import get_rag_service
from services.llm_service import get_llm_service
from loguru import logger
from datetime import datetime
import asyncio


class ResearchAgent:
    """
    Agent responsible for web research and knowledge gathering
    """
    
    def __init__(self):
        self.tavily = get_tavily_service()
        self.rag = get_rag_service()
        self.llm = get_llm_service()
    
    async def conduct_research(self, state: AgentState) -> AgentState:
        """
        Conduct comprehensive research for the document
        
        Args:
            state: Current agent state
            
        Returns:
            Updated state with research results
        """
        logger.info("Research Agent: Starting research")
        
        # Generate research queries
        queries = await self._generate_research_queries(state)
        state["research_queries"].extend(queries)
        
        logger.info(f"Generated {len(queries)} research queries")
        
        # Update state
        state["current_phase"] = "researching"
        state["conversation_history"].append({
            "role": "assistant",
            "content": f"🔍 Starting research on {len(queries)} topics...\n\n" +
                      "\n".join([f"- {q}" for q in queries]),
            "timestamp": datetime.now().isoformat()
        })
        
        # Conduct searches
        all_results = []
        for i, query in enumerate(queries, 1):
            try:
                logger.info(f"Researching ({i}/{len(queries)}): {query}")
                
                # Search
                results = await self.tavily.search(
                    query=query,
                    max_results=5,
                    search_depth="advanced"
                )
                
                # Convert to ResearchResult format
                for result in results:
                    all_results.append(ResearchResult(
                        title=result["title"],
                        url=result["url"],
                        content=result["content"],
                        relevance_score=result["score"],
                        timestamp=datetime.now()
                    ))
                
                logger.success(f"Found {len(results)} results for: {query}")
                
                # Small delay to respect rate limits
                await asyncio.sleep(0.5)
                
            except Exception as e:
                logger.error(f"Research failed for '{query}': {e}")
                error_msg = f"⚠️ Research failed for '{query}': {str(e)}"
                state["errors"].append(error_msg)
                
                # Notify user about specific failure if desired, or just summarize later
                # For now, let's just collect errors
        
        # Check if we have ANY results
        if not all_results:
            error_msg = "❌ **Critical Error:** research failed completely. No sources found.\n"
            error_msg += "Possible causes:\n"
            error_msg += "- Tavily API key is missing or invalid\n"
            error_msg += "- Network connectivity issues\n"
            error_msg += "- Rate limiting"
            
            state["conversation_history"].append({
                "role": "assistant",
                "content": error_msg,
                "timestamp": datetime.now().isoformat()
            })
            # We should probably stop here or return early, or let the planner try with zero info (likely hallucinate)
            # Let's add a system message so user sees it.
            return state
        
        # Add to state
        state["research_results"].extend(all_results)
        
        # Add to RAG system
        logger.info("Adding research results to RAG system")
        await self._populate_rag(all_results)
        state["knowledge_base_ready"] = True
        
        # Update conversation
        state["conversation_history"].append({
            "role": "assistant",
            "content": f"✅ Research completed!\n\n"
                      f"**Total Sources Found:** {len(all_results)}\n"
                      f"**Knowledge Base:** Ready\n\n"
                      f"I've gathered comprehensive information from {len(all_results)} sources. "
                      f"Ready to create the document outline!",
            "timestamp": datetime.now().isoformat()
        })
        
        state["agent_messages"].append({
            "agent": "researcher",
            "type": "research_completed",
            "data": {
                "total_sources": len(all_results),
                "queries": queries,
                "top_sources": [
                    {"title": r["title"], "url": r["url"]}
                    for r in all_results[:5]
                ]
            }
        })
        
        logger.success(f"Research completed: {len(all_results)} total sources")
        
        return state
    
    async def _generate_research_queries(self, state: AgentState) -> List[str]:
        """
        Generate targeted research queries based on outline
        
        Args:
            state: Current state
            
        Returns:
            List of search queries
        """
        req = state["user_requirements"]
        outline = state.get("outline", [])
        
        # If outline exists, generate queries per section
        if outline:
            prompt = f"""Generate specific research queries for each section of this document outline.

Topic: {req['topic']}
Document Type: {req.get('document_type', 'professional')}

Outline Sections:
{chr(10).join([f"- {s['title']}: {s['description']}" for s in outline])}

Generate 1-2 specific search queries for EACH section.
Each query should target finding high-quality, current information.

Output format (one query per line):
Section 1 query
Section 2 query
..."""
        else:
            # Generate general queries
            prompt = f"""Generate comprehensive research queries for a document about:

Topic: {req['topic']}
Document Type: {req.get('document_type', 'professional')}
Target Audience: {req.get('target_audience', 'general')}
Focus Areas: {', '.join(req.get('focus_areas', [])) if req.get('focus_areas') else 'general'}

Generate 5-8 diverse search queries that will gather:
- Overview and fundamentals
- Current state and trends
- Technical details
- Real-world applications
- Case studies and examples
- Statistics and data

Output one query per line, no numbering or bullets."""

        try:
            response = await self.llm.chat(
                messages=[{"role": "user", "content": prompt}],
                use_fast_model=True,
                temperature=0.5
            )
            
            # Parse queries (one per line)
            queries = [
                q.strip()
                for q in response.split("\n")
                if q.strip() and not q.strip().startswith("#")
            ]
            
            # Limit to reasonable number
            return queries[:10]
            
        except Exception as e:
            logger.error(f"Failed to generate research queries: {e}")
            # Fallback to basic queries
            return [
                req['topic'],
                f"{req['topic']} overview",
                f"{req['topic']} current trends",
                f"{req['topic']} applications"
            ]
    
    async def _populate_rag(self, results: List[ResearchResult]) -> None:
        """
        Add research results to RAG system
        
        Args:
            results: Research results to add
        """
        try:
            # Convert to format expected by RAG
            formatted_results = [
                {
                    "title": r["title"],
                    "url": r["url"],
                    "content": r["content"],
                    "score": r["relevance_score"]
                }
                for r in results
            ]
            
            chunks_added = await self.rag.add_research_results(formatted_results)
            logger.success(f"Added {chunks_added} chunks to RAG system")
            
        except Exception as e:
            logger.error(f"Failed to populate RAG: {e}")
            raise
    
    async def deep_dive_research(
        self,
        state: AgentState,
        section_title: str,
        section_keywords: List[str]
    ) -> List[ResearchResult]:
        """
        Conduct deep research for a specific section
        
        Args:
            state: Current state
            section_title: Section to research
            section_keywords: Keywords for the section
            
        Returns:
            Additional research results
        """
        logger.info(f"Deep dive research for section: {section_title}")
        
        topic = state["user_requirements"]["topic"]
        
        # Generate specific queries
        queries = [
            f"{topic} {section_title}",
            f"{topic} {section_title} examples",
            *[f"{topic} {kw}" for kw in section_keywords[:3]]
        ]
        
        results = []
        for query in queries:
            try:
                search_results = await self.tavily.search(
                    query=query,
                    max_results=3,
                    search_depth="advanced"
                )
                
                for result in search_results:
                    results.append(ResearchResult(
                        title=result["title"],
                        url=result["url"],
                        content=result["content"],
                        relevance_score=result["score"],
                        timestamp=datetime.now()
                    ))
                
                await asyncio.sleep(0.3)
                
            except Exception as e:
                logger.error(f"Deep dive search failed: {e}")
        
        # Add to RAG
        if results:
            await self._populate_rag(results)
        
        logger.success(f"Deep dive found {len(results)} additional sources")
        return results


# Singleton
_research_agent: 'ResearchAgent' = None

def get_research_agent() -> ResearchAgent:
    global _research_agent
    if _research_agent is None:
        _research_agent = ResearchAgent()
    return _research_agent
