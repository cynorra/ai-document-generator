"""
Tavily Service
Web research using Tavily API
"""
from typing import List, Dict, Optional
from tavily import TavilyClient
from loguru import logger
from config import settings
import asyncio


class TavilyService:
    """
    Handles web research using Tavily API
    """
    
    def __init__(self):
        self.client = TavilyClient(api_key=settings.tavily_api_key)
        self.max_results = 10
        self.search_depth = "advanced"  # basic or advanced
    
    async def search(
        self,
        query: str,
        max_results: Optional[int] = None,
        search_depth: str = "advanced",
        include_domains: Optional[List[str]] = None,
        exclude_domains: Optional[List[str]] = None
    ) -> List[Dict]:
        """
        Search the web for information
        
        Args:
            query: Search query
            max_results: Maximum number of results (default: 10)
            search_depth: 'basic' or 'advanced'
            include_domains: List of domains to include
            exclude_domains: List of domains to exclude
            
        Returns:
            List of search results with title, url, content, score
        """
        try:
            logger.info(f"Tavily search: {query}")
            
            # Run in thread pool (Tavily is sync)
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.client.search(
                    query=query,
                    max_results=max_results or self.max_results,
                    search_depth=search_depth,
                    include_domains=include_domains,
                    exclude_domains=exclude_domains,
                    include_answer=True,  # Get AI-generated answer
                    include_raw_content=True  # Get full page content
                )
            )
            
            results = []
            for item in response.get("results", []):
                results.append({
                    "title": item.get("title", ""),
                    "url": item.get("url", ""),
                    "content": item.get("content", ""),
                    "raw_content": item.get("raw_content", ""),
                    "score": item.get("score", 0.0),
                    "published_date": item.get("published_date")
                })
            
            # Add AI answer if available
            ai_answer = response.get("answer")
            if ai_answer:
                logger.info(f"Tavily AI Answer: {ai_answer[:100]}...")
            
            logger.success(f"Found {len(results)} results for: {query}")
            return results
            
        except Exception as e:
            logger.error(f"Tavily search failed: {e}")
            return []
    
    async def multi_search(
        self,
        queries: List[str],
        max_results_per_query: int = 5
    ) -> Dict[str, List[Dict]]:
        """
        Perform multiple searches concurrently
        
        Args:
            queries: List of search queries
            max_results_per_query: Max results per query
            
        Returns:
            Dict mapping query to results
        """
        logger.info(f"Running {len(queries)} searches concurrently")
        
        tasks = [
            self.search(query, max_results=max_results_per_query)
            for query in queries
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        output = {}
        for query, result in zip(queries, results):
            if isinstance(result, Exception):
                logger.error(f"Search failed for '{query}': {result}")
                output[query] = []
            else:
                output[query] = result
        
        total_results = sum(len(r) for r in output.values())
        logger.success(f"Multi-search completed: {total_results} total results")
        
        return output
    
    async def research_topic(
        self,
        topic: str,
        subtopics: Optional[List[str]] = None,
        max_results: int = 20
    ) -> Dict:
        """
        Comprehensive research on a topic
        
        Args:
            topic: Main topic
            subtopics: Optional list of subtopics to research
            max_results: Total results to gather
            
        Returns:
            Structured research data
        """
        logger.info(f"Comprehensive research on: {topic}")
        
        # Main topic search
        main_results = await self.search(
            query=topic,
            max_results=max_results // 2,
            search_depth="advanced"
        )
        
        # Subtopic searches
        subtopic_results = {}
        if subtopics:
            for subtopic in subtopics:
                query = f"{topic} {subtopic}"
                results = await self.search(
                    query=query,
                    max_results=max_results // (len(subtopics) * 2),
                    search_depth="advanced"
                )
                subtopic_results[subtopic] = results
        
        return {
            "topic": topic,
            "main_results": main_results,
            "subtopic_results": subtopic_results,
            "total_sources": len(main_results) + sum(
                len(r) for r in subtopic_results.values()
            )
        }
    
    async def get_page_content(self, url: str) -> Optional[str]:
        """
        Extract full content from a specific URL
        
        Args:
            url: URL to extract
            
        Returns:
            Page content or None
        """
        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.client.extract(urls=[url])
            )
            
            if response and "results" in response and len(response["results"]) > 0:
                return response["results"][0].get("raw_content", "")
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to extract content from {url}: {e}")
            return None


# Singleton instance
_tavily_service: Optional[TavilyService] = None

def get_tavily_service() -> TavilyService:
    """Get singleton Tavily service"""
    global _tavily_service
    if _tavily_service is None:
        _tavily_service = TavilyService()
    return _tavily_service
