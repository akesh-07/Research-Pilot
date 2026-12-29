import arxiv
import re
from typing import List, Dict
from app.core.logging import logger

class ArxivService:
    def __init__(self):
        """Configure the rate-limited arXiv API client."""
        self.client = arxiv.Client(
            page_size=5,
            delay_seconds=3,
            num_retries=3
        )

    def clean_query(self, raw_query: str, max_terms: int = 4) -> str:
        """Convert free-form query text into an arXiv boolean AND query of core terms."""
        # Remove possessives ('s) and punctuation so arXiv doesn't treat 's' as a token
        cleaned = re.sub(r"['’]s\b", "", raw_query)
        cleaned = re.sub(r'[\?\!\.\:\;\,\"\'\-\(\)]', ' ', cleaned)
        stopwords = {"of", "the", "and", "for", "with", "in", "on", "to", "a", "an", "design", "novel", "small", "molecule", "molecules", "off", "target"}
        words = [w for w in cleaned.split() if len(w) > 1 and w.lower() not in stopwords]
        selected = words[:max_terms] if words else cleaned.split()[:max_terms]
        if not selected:
            return raw_query
        return " AND ".join(f"all:{w}" for w in selected)

    def _run_search(self, query_str: str, max_results: int) -> List[Dict]:
        """Execute an arXiv search and normalize paper metadata fields."""
        search = arxiv.Search(
            query=query_str,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.Relevance
        )
        papers = []
        for result in self.client.results(search):
            authors = [author.name for author in result.authors[:4]]
            if len(result.authors) > 4:
                authors.append("et al.")

            abstract = re.sub(r'\s+', ' ', result.summary).strip()
            title = re.sub(r'\s+', ' ', result.title).strip()

            papers.append({
                "title": title,
                "authors": authors,
                "year": result.published.year if result.published else None,
                "url": result.entry_id,
                "pdf_url": result.pdf_url,
                "abstract": abstract,
                "primary_category": result.primary_category
            })
        return papers

    def search_papers(self, query: str, max_results: int = 4) -> List[Dict]:
        """
        Search arXiv for relevant scientific papers and return structured metadata.
        """
        cleaned_query = self.clean_query(query, max_terms=4)
        logger.info(f"Searching arXiv for: '{cleaned_query}' (max_results={max_results})")
        
        try:
            papers = self._run_search(cleaned_query, max_results)
            if not papers:
                broader_query = self.clean_query(query, max_terms=2)
                if broader_query and broader_query != cleaned_query:
                    logger.info(f"arXiv returned 0 results; retrying with broader query: '{broader_query}'")
                    papers = self._run_search(broader_query, max_results)

            logger.info(f"Retrieved {len(papers)} papers from arXiv.")
            return papers
        except Exception as e:
            logger.error(f"Error querying arXiv: {e}")
            return []

arxiv_service = ArxivService()
