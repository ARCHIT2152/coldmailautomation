import google.generativeai as genai
import config
import logging
from tenacity import retry, wait_exponential, stop_after_attempt
import json
import re

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

if config.GEMINI_API_KEY:
    genai.configure(api_key=config.GEMINI_API_KEY)

class EmailGenerator:
    def __init__(self):
        # Using gemini-3.5-flash to utilize remaining RPD
        self.model = genai.GenerativeModel('models/gemini-3.5-flash')

    @retry(wait=wait_exponential(multiplier=2, min=4, max=60), stop=stop_after_attempt(4))
    def _call_gemini(self, prompt: str) -> dict:
        response = self.model.generate_content(prompt)
        text = response.text.strip()
        
        # Robust JSON extraction
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            text = match.group(0)
            
        return json.loads(text)

    def generate_emails(self, company_name: str, company_info: str, match_reasoning: str, contact_name: str = "Hiring Team") -> dict:
        """
        Generates highly personalized emails based on company info and user's profile.
        """
        prompt = f"""
        You are an expert cold-email writer helping {config.USER_NAME} (a {config.USER_ROLE}) reach out to companies for potential roles/internships.
        
        CANDIDATE'S PROFILE:
        {config.USER_RESUME_SUMMARY}
        
        STEP 1 — RESEARCH:
        Review the following provided information about {company_name} to understand what they do, their recent news, and why it's interesting:
        COMPANY INFO SCRAPED FROM WEBSITE:
        {company_info[:4000]}
        
        WHY THEY ARE A MATCH:
        {match_reasoning}

        If the research returns no reliable information, do NOT fabricate facts — fall back to a more general but still non-generic angle based on the company's known industry/category.

        STEP 2 — WRITE THE EMAIL:
        Write a short, specific cold email to {contact_name} at {company_name} following these rules:

        STRUCTURE:
        1. Subject line: specific and non-generic (NOT "Interested in {company_name}"). Reference a concrete hook — e.g. a product, a problem they solve, or a shared interest. Under 60 characters.
        2. Opening line: Show you've done your homework. Reference ONE specific, real thing about the company (a product feature, a recent launch, their mission, a technical approach) — not "I am very interested in your work."
        3. Bridge: Connect that specific thing to ONE relevant piece of the candidate's background (a project, skill, or experience) — explain WHY it's relevant, not just that it exists.
        4. Ask: A clear, low-friction call to action (e.g., "Would you be open to a 15-minute call?" or "Is there a role on the team I could apply to?"). Avoid vague asks like "could we connect?"
        5. Sign-off: {config.USER_NAME}, and 1-line credibility signal (e.g., current role/degree, portfolio/LinkedIn link if available).

        TONE & CONSTRAINTS:
        - Conversational, confident, not desperate or overly formal
        - 100-150 words MAX in the body
        - No buzzwords ("passionate," "synergy," "leverage," "dynamic environment")
        - No generic filler sentences that could apply to any company
        - Must include at least one fact specific to {company_name} that proves real research was done
        - Do not invent facts, statistics, or quotes about the company
        
        Also generate:
        - A short 300-character LinkedIn connection request message based on the same principles.
        
        OUTPUT FORMAT:
        Provide a JSON object exactly like this:
        {{
            "subject": "String - The email subject line",
            "body": "String - The full email body, formatted with newlines (\\n).",
            "linkedin_message": "String - The short LinkedIn note."
        }}
        """
        
        try:
            result = self._call_gemini(prompt)
            return {
                "subject": result.get("subject", ""),
                "body": result.get("body", ""),
                "linkedin_message": result.get("linkedin_message", "")
            }
        except Exception as e:
            logger.error(f"Error generating email for {company_name}: {e}")
            error_msg = str(e)
            if "ResourceExhausted" in error_msg or "429" in error_msg:
                error_msg = f"Gemini API Quota Exhausted! You have hit the Free Tier limit (Max {getattr(config, 'GEMINI_RPM_LIMIT', 5)} req/min or Daily limit). Please wait 60 seconds and try again."
            return {"error": error_msg}

    def generate_follow_up(self, company_name: str, original_body: str) -> dict:
        """
        Generates a short, polite follow-up email referring to the original email.
        """
        prompt = f"""
        You are an expert cold-email writer helping {config.USER_NAME} follow up on a previous cold email sent to {company_name}.
        
        ORIGINAL EMAIL SENT 4 DAYS AGO:
        {original_body}
        
        STEP 1 — WRITE THE FOLLOW-UP:
        Write a very short (2-3 sentences max) polite follow-up.
        It should:
        1. Gently bump the original email.
        2. Reiterate a tiny bit of value or just ask if they had time to review it.
        3. Be extremely low friction (e.g. "Just floating this to the top of your inbox", "No rush, but wanted to follow up...").
        4. Sign off with {config.USER_NAME}.
        
        Do NOT write a subject line. We will prepend "Re: " to the original subject.
        
        OUTPUT FORMAT:
        Provide a JSON object exactly like this:
        {{
            "body": "String - The follow up email body"
        }}
        """
        try:
            result = self._call_gemini(prompt)
            return {"body": result.get("body", "")}
        except Exception as e:
            logger.error(f"Error generating follow up for {company_name}: {e}")
            return {"error": str(e)}

if __name__ == "__main__":
    gen = EmailGenerator()
    res = gen.generate_emails("OpenAI", "We are building AGI to benefit all of humanity.", "Strong AI alignment.")
    print(res['subject'])
    print(res['body'])
