import asyncio
import aiohttp
import nest_asyncio
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import urllib.robotparser
import logging
import re
import json

nest_asyncio.apply()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class CompanyResearcher:
    def __init__(self, user_agent="ColdOutreachBot/2.0 (+http://localhost)"):
        self.user_agent = user_agent
        
        self.hiring_keywords = [
            "we are hiring", "join our team", "internship", "apply now", 
            "open positions", "careers", "hiring interns", "remote internship"
        ]

    def can_fetch(self, url: str) -> bool:
        try:
            parsed = urlparse(url)
            base = f"{parsed.scheme}://{parsed.netloc}"
            rp = urllib.robotparser.RobotFileParser()
            rp.set_url(urljoin(base, "/robots.txt"))
            rp.read()
            return rp.can_fetch(self.user_agent, url)
        except:
            return True

    async def async_get_page_content(self, session: aiohttp.ClientSession, url: str) -> str:
        if not self.can_fetch(url):
            return ""
        try:
            async with session.get(url, timeout=10) as resp:
                if resp.status == 200:
                    return await resp.text()
                return ""
        except Exception as e:
            return ""

    async def async_scrape_company(self, session: aiohttp.ClientSession, website_url: str) -> dict:
        logger.info(f"Scraping: {website_url}")
        
        html = await self.async_get_page_content(session, website_url)
        soup = BeautifulSoup(html, 'html.parser')
        
        for script in soup(["script", "style"]):
            script.decompose()
            
        raw_text = soup.get_text(separator=' ', strip=True)
        raw_text_lower = raw_text.lower()
        
        # 1. Detect Hiring Signals
        found_signals = [k for k in self.hiring_keywords if k in raw_text_lower]
        
        # 2. Extract Emails with fallback permutations
        emails = list(set(re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', html)))
        emails = [e for e in emails if not e.startswith('hello@') and not e.endswith('sentry.io')]
        
        hr_email = next((e for e in emails if any(k in e.lower() for k in ['career','hr','talent','founder'])), "")
        if not hr_email:
            domain = urlparse(website_url).netloc.replace("www.", "")
            hr_email = emails[0] if emails else f"careers@{domain}"
        
        # 3. Find Careers Page
        careers_url = ""
        for a in soup.find_all('a', href=True):
            if 'career' in a['href'].lower() or 'job' in a['href'].lower():
                careers_url = urljoin(website_url, a['href'])
                break
                
        # Scrape careers page if exists to add to raw text
        if careers_url:
            c_html = await self.async_get_page_content(session, careers_url)
            c_soup = BeautifulSoup(c_html, 'html.parser')
            for script in c_soup(["script", "style"]): script.decompose()
            c_text = c_soup.get_text(separator=' ', strip=True)
            raw_text += "\n" + c_text
            
            # Re-check signals on careers page
            found_signals.extend([k for k in self.hiring_keywords if k in c_text.lower()])
            found_signals = list(set(found_signals))
            
        return {
            "website": website_url,
            "description_text": raw_text[:5000],
            "hr_email": hr_email,
            "careers_url": careers_url,
            "hiring_signals": ",".join(found_signals)
        }

    async def _async_scrape_multiple(self, urls: list) -> list:
        async with aiohttp.ClientSession(headers={"User-Agent": self.user_agent}) as session:
            tasks = [self.async_scrape_company(session, url) for url in urls]
            return await asyncio.gather(*tasks)

    def scrape_multiple(self, urls: list) -> list:
        return asyncio.run(self._async_scrape_multiple(urls))

if __name__ == "__main__":
    r = CompanyResearcher()
    print(r.scrape_multiple(["https://www.anthropic.com"]))
