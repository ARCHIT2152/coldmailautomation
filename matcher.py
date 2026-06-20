import google.generativeai as genai
import config
import logging
import json
from tenacity import retry, wait_exponential, stop_after_attempt

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

if config.GEMINI_API_KEY:
    genai.configure(api_key=config.GEMINI_API_KEY)
else:
    logger.warning("GEMINI_API_KEY not found in environment.")

class Matcher:
    def __init__(self):
        # Using gemini-2.5-flash as Pro is not available on free tier
        self.model = genai.GenerativeModel('gemini-2.5-flash')

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def calculate_matches_batch(self, companies_data: list) -> dict:
        """
        Takes a list of company dicts (from researcher) and extracts all structured data 
        AND calculates match scores in a single batch API call.
        """
        if not companies_data:
            return {}
            
        logger.info(f"Batch analyzing {len(companies_data)} companies via Gemini...")
        
        # Prepare input JSON
        input_json = json.dumps([
            {
                "website": c["website"],
                "hiring_signals": c["hiring_signals"],
                "description": c["description_text"]
            } for c in companies_data
        ], indent=2)

        prompt = f"""
        You are an expert AI recruiter matching {config.USER_NAME} ({config.USER_ROLE}) to multiple companies.
        
        INPUT DATA:
        {input_json}
        
        RUBRIC (Calculate score out of 100):
        1. 20 points: Uses Python and Machine Learning.
        2. 20 points: Works in AI, Data Science, or Generative AI.
        3. 20 points: Computer Vision opportunities (image processing, YOLO, etc.)
        4. 20 points: Currently hiring interns (Based on signals)
        5. 20 points: Small startup where interns can contribute significantly.
        
        TASK:
        For EACH company in the input, evaluate it against the rubric and extract key information.
        
        OUTPUT FORMAT (Strict JSON Object keyed by website):
        {{
            "website_url_here": {{
                "score": Integer (0-100),
                "reasoning": "String - Short paragraph explaining the score.",
                "hiring_probability": "High/Medium/Low",
                "email_angle": "String - One sentence suggesting what to focus on in the cold email.",
                "industry": "String",
                "company_size": "String",
                "funding_stage": "String",
                "tech_stack": "String (Comma separated)",
                "remote_opportunities": true/false
            }}
        }}
        """
        
        try:
            response = self.model.generate_content(prompt)
            text = response.text.strip()
            if text.startswith("```json"): text = text[7:]
            if text.endswith("```"): text = text[:-3]
                
            results = json.loads(text.strip())
            return results
        except Exception as e:
            logger.error(f"Error in batch match: {e}")
            raise # Raise to trigger tenacity retry

