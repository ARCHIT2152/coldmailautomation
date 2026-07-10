from duckduckgo_search import DDGS
from urllib.parse import urlparse
import time
import logging
import re

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

import google.generativeai as genai
import os
import json
from dotenv import load_dotenv

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

class CompanyDiscoverer:
    def __init__(self):
        # We now use Gemini for intelligent startup discovery instead of DuckDuckGo
        self.model = genai.GenerativeModel('models/gemini-3.5-flash')

    def run_advanced_discovery(self, max_queries: int = 3, results_per_query: int = 5) -> list[dict]:
        """
        Uses Gemini to intelligently discover relevant Indian AI startups.
        """
        num_startups = max_queries * results_per_query
        
        prompt = f"""
        You are an expert AI/ML technical recruiter in India.
        I need a list of EXACTLY {num_startups} Indian AI/ML startups.
        
        REQUIREMENTS:
        1. Must be ACTUAL Indian startups (e.g., Sarvam AI, Krutrim, Wysa, Qure.ai, KissanAI, etc.).
        2. Must be working on Artificial Intelligence, Machine Learning, Computer Vision, or Generative AI.
        3. EXCLUDE giant corporations (no Google, no OpenAI, no TCS, no Infosys).
        4. Focus on companies that are likely to hire interns.
        
        Output EXACTLY a valid JSON list of objects and NOTHING ELSE. Do not include markdown codeblocks if possible, just the raw JSON array.
        Format:
        [
            {{
                "name": "Startup Name",
                "website": "https://www.startupwebsite.com",
                "job_post_url": "https://www.startupwebsite.com/careers",
                "discovery_query": "Gemini AI Discovery"
            }}
        ]
        """
        logger.info(f"Asking Gemini to discover {num_startups} startups...")
        
        try:
            response = self.model.generate_content(prompt)
            
            text = response.text.strip()
            # Clean up markdown code blocks if present
            if text.startswith("```json"):
                text = text[7:]
            if text.startswith("```"):
                text = text[3:]
            if text.endswith("```"):
                text = text[:-3]
                
            discovered_companies = json.loads(text.strip())
            logger.info(f"Successfully discovered {len(discovered_companies)} startups via Gemini.")
            return discovered_companies
            
        except Exception as e:
            logger.error(f"Error during Gemini discovery: {e}")
            logger.error(f"Raw response was: {response.text if 'response' in locals() else 'None'}")
            return []

    def run_serpapi_discovery(self, query: str, location: str, serpapi_key: str) -> list[dict]:
        """
        Uses SerpApi's Google Jobs engine to find actively hiring companies.
        """
        if not serpapi_key:
            logger.error("No SerpApi key provided.")
            return []

        from serpapi import GoogleSearch
        
        params = {
            "engine": "google_jobs",
            "q": query,
            "location": location,
            "api_key": serpapi_key,
            "hl": "en",
        }
        
        logger.info(f"Querying SerpApi for jobs: {query} in {location}...")
        try:
            search = GoogleSearch(params)
            results = search.get_dict()
            
            jobs = results.get("jobs_results", [])
            discovered = []
            
            for job in jobs:
                company_name = job.get("company_name", "")
                title = job.get("title", "")
                
                # Try to get the direct apply link or share link
                apply_links = job.get("apply_options", [])
                job_url = ""
                if apply_links:
                    job_url = apply_links[0].get("link", "")
                else:
                    job_url = job.get("share_link", "")
                    
                # To be consistent with existing DB schema, we try to guess the website
                # We'll just put the company name for now, researcher will try to resolve it.
                website_guess = f"https://www.google.com/search?q={company_name.replace(' ', '+')}+website"
                
                if company_name and company_name not in [c["name"] for c in discovered]:
                    discovered.append({
                        "name": company_name,
                        "website": website_guess,  # Researcher will find the real website
                        "job_post_url": job_url,
                        "discovery_query": f"SerpApi: {title}"
                    })
            
            logger.info(f"SerpApi found {len(discovered)} unique hiring companies.")
            return discovered
            
        except Exception as e:
            logger.error(f"Error during SerpApi discovery: {e}")
            return []

if __name__ == "__main__":
    discoverer = CompanyDiscoverer()
    # Test discovery
    comps = discoverer.run_advanced_discovery(max_queries=2, results_per_query=3)
    for c in comps:
        print(f"{c['name']} - {c['website']}")
