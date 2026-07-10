import os
from dotenv import load_dotenv

load_dotenv(override=True)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
SERPAPI_KEY = os.getenv("SERPAPI_KEY")
APOLLO_API_KEY = os.getenv("APOLLO_API_KEY")
GEMINI_RPM_LIMIT = int(os.getenv("GEMINI_RPM_LIMIT", 5))
GOOGLE_SHEET_URL = os.getenv("GOOGLE_SHEET_URL", "")
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
SENDER_PASSWORD = os.getenv("SENDER_PASSWORD")
USER_NAME = os.getenv("USER_NAME", "Archit Bankey")
USER_ROLE = os.getenv("USER_ROLE", "AI/ML Intern")
USER_RESUME_SUMMARY = os.getenv("USER_RESUME_SUMMARY", "")
MAX_EMAILS_PER_DAY = int(os.getenv("MAX_EMAILS_PER_DAY", 20))
