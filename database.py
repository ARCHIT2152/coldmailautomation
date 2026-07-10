import os
from sqlalchemy import create_engine, Column, Integer, String, Boolean, Float, DateTime, Text
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime

Base = declarative_base()

class Company(Base):
    __tablename__ = 'companies'
    
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)
    website = Column(String(255))
    industry = Column(String(255))
    company_size = Column(String(100))
    funding_stage = Column(String(100))
    description = Column(Text)
    tech_stack = Column(Text)
    hr_email = Column(String(255))
    careers_url = Column(String(255))
    linkedin_url = Column(String(255))
    
    # New Fields for Upgraded System
    hiring_signals = Column(Text) # Comma separated or JSON string
    remote_opportunities = Column(Boolean, default=False)
    recruiter_names = Column(Text)
    founder_names = Column(Text)
    
    # Scoring
    match_score = Column(Float, default=0.0)
    match_reasoning = Column(Text)
    
    status = Column(String(50), default="New") # New, Researched, Scored, Emailed, Rejected
    date_added = Column(DateTime, default=datetime.utcnow)
    
class OutreachCampaign(Base):
    __tablename__ = 'outreach_campaigns'
    
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, nullable=False)
    contact_email = Column(String(255), nullable=False)
    subject = Column(String(255))
    body = Column(Text)
    linkedin_message = Column(Text)
    status = Column(String(50), default="Pending") # Pending, Sent, Failed
    date_generated = Column(DateTime, default=datetime.utcnow)
    date_sent = Column(DateTime)
    follow_up_1_date = Column(DateTime)
    follow_up_1_body = Column(Text)
    follow_up_1_status = Column(String(50), default="Pending") # Pending, Sent, Skipped
    follow_up_2_date = Column(DateTime)
    is_replied = Column(Boolean, default=False)

# Setup database connection - using a new file to avoid conflicts
DB_PATH = os.path.join(os.path.dirname(__file__), 'crm_v2.db')
engine = create_engine(f'sqlite:///{DB_PATH}')
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

if __name__ == "__main__":
    init_db()
    print(f"Database initialized at {DB_PATH}")
