import google.generativeai as genai
import config
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

if config.GEMINI_API_KEY:
    genai.configure(api_key=config.GEMINI_API_KEY)

class EmailGenerator:
    def __init__(self):
        # Using gemini-2.5-flash as Pro is not available on free tier
        self.model = genai.GenerativeModel('gemini-2.5-flash')

    def generate_emails(self, company_name: str, company_info: str, match_reasoning: str, contact_name: str = "Hiring Team") -> dict:
        """
        Generates highly personalized emails based on company info and user's profile.
        """
        prompt = f"""
        You are {config.USER_NAME}, a highly ambitious {config.USER_ROLE}.
        You are writing a cold email to {contact_name} at {company_name} to inquire about a potential internship.
        
        YOUR PROFILE:
        {config.USER_RESUME_SUMMARY}
        
        COMPANY INFO:
        {company_info[:4000]}
        
        WHY YOU ARE A MATCH (AI Analysis):
        {match_reasoning}
        
        TASK:
        Write a highly personalized, professional, and enthusiastic cold email. 
        RULES:
        1. Avoid generic templates ("I hope this email finds you well", "I am writing to express my interest..."). Start strong.
        2. Mention something specific about the company's work/product from the COMPANY INFO.
        3. Explain why your projects (e.g., Weapon Detection with YOLOv8, Mental Health Classifier) are relevant to them.
        4. Mention the specific technologies you know that align with their stack.
        5. Politely ask if they have any internship opportunities or if they'd be open to a quick chat.
        6. Keep it concise, under 200 words if possible.
        
        Also generate:
        - A compelling subject line.
        - A short 300-character LinkedIn connection request message.
        
        OUTPUT FORMAT:
        Provide a JSON object exactly like this:
        {{
            "subject": "String - The email subject line",
            "body": "String - The full email body, formatted with newlines (\\n). End with your name.",
            "linkedin_message": "String - The short LinkedIn note."
        }}
        """
        
        try:
            response = self.model.generate_content(prompt)
            import json
            text = response.text.strip()
            if text.startswith("```json"):
                text = text[7:]
            if text.endswith("```"):
                text = text[:-3]
                
            result = json.loads(text.strip())
            return {
                "subject": result.get("subject", ""),
                "body": result.get("body", ""),
                "linkedin_message": result.get("linkedin_message", "")
            }
        except Exception as e:
            logger.error(f"Error generating email for {company_name}: {e}")
            return {
                "subject": f"Interested in {company_name}",
                "body": f"Hi {contact_name},\n\nI am very interested in your work at {company_name}. Could we connect?\n\nBest,\n{config.USER_NAME}",
                "linkedin_message": f"Hi {contact_name}, I love the work {company_name} is doing in AI. I'm a B.Tech AI/ML student and would love to connect!"
            }

if __name__ == "__main__":
    gen = EmailGenerator()
    res = gen.generate_emails("OpenAI", "We are building AGI to benefit all of humanity.", "Strong AI alignment.")
    print(res['subject'])
    print(res['body'])
