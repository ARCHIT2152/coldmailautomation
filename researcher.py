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

    async def async_get_apollo_email(self, session: aiohttp.ClientSession, domain: str) -> str:
        import config
        apollo_key = getattr(config, "APOLLO_API_KEY", "")
        if not apollo_key:
            return ""
            
        url = "https://api.apollo.io/v1/people/search"
        headers = {
            "Cache-Control": "no-cache",
            "Content-Type": "application/json"
        }
        data = {
            "api_key": apollo_key,
            "q_organization_domains": domain,
            "person_titles": ["HR", "Human Resources", "Recruiter", "Founder", "CEO", "Talent", "People"],
            "per_page": 5
        }
        
        try:
            async with session.post(url, headers=headers, json=data, timeout=10) as resp:
                if resp.status == 200:
                    result = await resp.json()
                    people = result.get("people", [])
                    for person in people:
                        if person.get("email"):
                            logger.info(f"Apollo found email: {person['email']} for {person.get('name')}")
                            return person["email"]
        except Exception as e:
            logger.error(f"Apollo API error: {e}")
            
        return ""

    async def async_scrape_company(self, session: aiohttp.ClientSession, website_url: str) -> dict:
        logger.info(f"Scraping: {website_url}")
        
        html = await self.async_get_page_content(session, website_url)
        soup = BeautifulSoup(html, 'html.parser')
        
        for script in soup(["script", "style"]):
            script.decompose()
            
        raw_text = soup.get_text(separator=' ', strip=True)
        raw_text_lower = raw_text.lower()
        
        found_signals = [k for k in self.hiring_keywords if k in raw_text_lower]
        
        # Deep Crawl URLs to find about/team/contact/careers
        domain = urlparse(website_url).netloc.replace("www.", "")
        deep_links = set()
        for a in soup.find_all('a', href=True):
            href = a['href'].lower()
            if any(p in href for p in ['about', 'team', 'contact', 'career', 'job']):
                full_url = urljoin(website_url, a['href'])
                if domain in full_url:
                    deep_links.add(full_url)
        
        # Gather all HTML for deeper inspection
        all_html = html
        if deep_links:
            # Limit to max 4 deep links to avoid hanging
            tasks = [self.async_get_page_content(session, link) for link in list(deep_links)[:4]]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for res in results:
                if isinstance(res, str):
                    all_html += "\n" + res
                    s = BeautifulSoup(res, 'html.parser')
                    for script in s(["script", "style"]): script.decompose()
                    t = s.get_text(separator=' ', strip=True)
                    raw_text += "\n" + t
                    found_signals.extend([k for k in self.hiring_keywords if k in t.lower()])
                    
        found_signals = list(set(found_signals))
        
        # TIER 1: Regex Web Crawling
        emails = list(set(re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', all_html)))
        emails = [e for e in emails if not any(x in e for x in ['sentry.io', 'w3.org', '.png', '.jpg', 'example.com'])]
        
        hr_email = ""
        human_email = next((e for e in emails if any(k in e.lower() for k in ['career','hr','talent','founder'])), "")
        
        if human_email:
            hr_email = human_email
            logger.info(f"Tier 1 (Web Crawl) found HR email: {hr_email}")
        else:
            name_emails = [e for e in emails if not any(k in e.lower() for k in ['info@', 'contact@', 'hello@', 'support@', 'sales@', 'admin@'])]
            if name_emails:
                hr_email = name_emails[0]
                logger.info(f"Tier 1 (Web Crawl) found personal email: {hr_email}")
                
        # TIER 2: Apollo API
        if not hr_email:
            logger.info(f"Tier 1 failed for {domain}. Trying Tier 2 (Apollo API)...")
            apollo_email = await self.async_get_apollo_email(session, domain)
            if apollo_email:
                hr_email = apollo_email
                logger.info(f"Tier 2 (Apollo API) succeeded: {hr_email}")
                
        # TIER 3: Fallback
        if not hr_email:
            logger.info(f"Tier 2 failed for {domain}. Using Tier 3 Fallback.")
            hr_email = emails[0] if emails else f"careers@{domain}"
            
        return {
            "website": website_url,
            "description_text": raw_text[:5000],
            "hr_email": hr_email,
            "careers_url": next((l for l in deep_links if 'career' in l or 'job' in l), ""),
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
