import streamlit as st
import pandas as pd
from datetime import datetime
import config
import importlib

# Force reload all local modules to bypass Streamlit/Python caching
import database
import discovery
import researcher
import matcher
import generator
import mailer

importlib.reload(database)
importlib.reload(discovery)
importlib.reload(researcher)
importlib.reload(matcher)
importlib.reload(generator)
importlib.reload(mailer)

from database import SessionLocal, Company, OutreachCampaign, init_db
from discovery import CompanyDiscoverer
from researcher import CompanyResearcher
from matcher import Matcher
from generator import EmailGenerator
from mailer import Mailer

# Initialize DB (creates crm_v2.db if missing)
init_db()

st.set_page_config(page_title="AI India Startup CRM", layout="wide")

def get_db():
    db = SessionLocal()
    try:
        return db
    except Exception as e:
        st.error(f"Database error: {e}")
        return None

# --- Initialize Modules ---
def load_modules():
    return {
        "discoverer": CompanyDiscoverer(),
        "researcher": CompanyResearcher(),
        "matcher": Matcher(),
        "generator": EmailGenerator(),
        "mailer": Mailer()
    }

modules = load_modules()

st.title("🇮🇳 AI-Powered Indian Startup Discovery Platform")
st.markdown(f"**User Profile:** {config.USER_NAME} | {config.USER_ROLE}")

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["Top 20 Startups", "1. Discover", "2. Run AI Analysis", "3. Review & Mail", "All Analysis", "Raw CRM Database"])

# --- TAB 1: TOP 20 STARTUPS ---
with tab1:
    st.header("🏆 Top 20 Recommended Indian Startups")
    db = get_db()
    
    # Get top 20 companies scored >= 60
    top_comps = db.query(Company).filter(
        Company.match_score >= 60,
        Company.status.in_(["Scored", "Generated", "Emailed"])
    ).order_by(Company.match_score.desc()).limit(20).all()
    
    if not top_comps:
        st.info("No companies scored above 60 yet. Run Discovery and Analysis first!")
    else:
        for c in top_comps:
            with st.expander(f"⭐ {int(c.match_score)}/100 | {c.name} ({c.status})"):
                col1, col2 = st.columns(2)
                with col1:
                    st.write(f"**Website:** {c.website}")
                    st.write(f"**Hiring Probability:** {c.hiring_signals}") # Repurposing this field or adding another logic
                    st.write(f"**Industry:** {c.industry}")
                    st.write(f"**Size/Funding:** {c.company_size} | {c.funding_stage}")
                with col2:
                    st.write(f"**Why it matches:** {c.match_reasoning}")
                    st.write(f"**Remote:** {'Yes' if c.remote_opportunities else 'No'}")
                    if c.status == "Scored":
                        if st.button(f"Generate Email for {c.name}", key=f"gen_{c.id}"):
                            with st.spinner("Generating email..."):
                                email_data = modules["generator"].generate_emails(c.name, c.description, c.match_reasoning)
                                campaign = OutreachCampaign(
                                    company_id=c.id, contact_email=c.hr_email or "unknown@email.com",
                                    subject=email_data["subject"], body=email_data["body"], linkedin_message=email_data["linkedin_message"]
                                )
                                db.add(campaign)
                                c.status = "Generated"
                                db.commit()
                                st.success("Email generated! Go to Review & Mail.")
                                st.rerun()

# --- TAB 2: DISCOVER ---
with tab2:
    st.header("🔍 Discover Indian Startups")
    st.write("This will run advanced Google Dorks across Wellfound, LinkedIn, Lever, Greenhouse, etc., to find active Indian AI startups.")
    
    col1, col2 = st.columns(2)
    max_queries = col1.number_input("Number of Dork Queries to run", min_value=1, max_value=10, value=3)
    res_per_query = col2.number_input("Results per Query", min_value=1, max_value=20, value=5)
    
    if st.button("Run Automated Discovery Pipeline"):
        with st.spinner("Executing Advanced Search Queries..."):
            results = modules["discoverer"].run_advanced_discovery(int(max_queries), int(res_per_query))
            if results:
                added_count = 0
                for r in results:
                    exists = db.query(Company).filter(Company.name == r['name']).first()
                    if not exists:
                        new_comp = Company(name=r['name'], website=r['website'], linkedin_url=r.get('job_post_url'), status="New")
                        db.add(new_comp)
                        added_count += 1
                db.commit()
                st.success(f"Discovered {len(results)} companies. Added {added_count} new startups to CRM.")
                st.dataframe(pd.DataFrame(results))
            else:
                st.warning("No companies found.")

# --- TAB 3: RUN AI ANALYSIS ---
with tab3:
    st.header("🧠 Research & Match")
    st.write("Scrape websites, detect hiring signals, and calculate Match Score (Discard < 60).")
    
    new_comps = db.query(Company).filter(Company.status.in_(["New", "Rejected"])).all()
    if not new_comps:
        st.info("No 'New' or 'Rejected' companies to analyze.")
    else:
        st.write(f"Found {len(new_comps)} companies ready for analysis.")
        
        # Allow user to select which companies to analyze
        options = {c.name: c for c in new_comps}
        selected_names = st.multiselect("Select companies to analyze:", list(options.keys()), default=list(options.keys()))
        
        if st.button("Analyze Selected Companies"):
            if not selected_names:
                st.warning("Please select at least one company.")
            else:
                selected_comps = [options[name] for name in selected_names]
                try:
                    with st.spinner(f"Scraping {len(selected_comps)} websites concurrently..."):
                        urls = [c.website for c in selected_comps]
                        scraped_data_list = modules["researcher"].scrape_multiple(urls)
                    
                    with st.spinner("Batch processing with Gemini AI..."):
                        batch_results = modules["matcher"].calculate_matches_batch(scraped_data_list)
                    
                    progress_bar = st.progress(0)
                    with st.spinner("Updating database..."):
                        for i, comp in enumerate(selected_comps):
                            # Find scraped data
                            scraped = next((s for s in scraped_data_list if s["website"] == comp.website), {})
                            comp.description = scraped.get("description_text", "")
                            comp.hr_email = scraped.get("hr_email", "")
                            comp.careers_url = scraped.get("careers_url", "")
                            comp.hiring_signals = scraped.get("hiring_signals", "")
                            
                            # Find matched data
                            res = batch_results.get(comp.website, {})
                            if not res:
                                comp.status = "Error"
                                comp.match_reasoning = "Failed to parse batch response."
                            else:
                                comp.match_score = res.get("score", 0)
                                comp.match_reasoning = res.get("reasoning", "")
                                comp.industry = res.get("industry", "Unknown")
                                comp.company_size = res.get("company_size", "Unknown")
                                comp.funding_stage = res.get("funding_stage", "Unknown")
                                comp.tech_stack = res.get("tech_stack", "")
                                
                                remote_opps = res.get("remote_opportunities", False)
                                if isinstance(remote_opps, str):
                                    comp.remote_opportunities = remote_opps.strip().lower() == "true"
                                else:
                                    comp.remote_opportunities = bool(remote_opps)

                                if comp.match_score < 60:
                                    comp.status = "Rejected"
                                else:
                                    comp.status = "Scored"
                            
                            progress_bar.progress((i + 1) / len(selected_comps))
                            
                        db.commit()
                    st.success("Batch Analysis complete! Check the Top 20 tab.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Analysis failed: {e}")

# --- TAB 4: REVIEW & MAIL ---
with tab4:
    st.header("✉️ Review & Approve Emails")
    pending_campaigns = db.query(OutreachCampaign).filter(OutreachCampaign.status == "Pending").all()
    
    if not pending_campaigns:
        st.info("No pending emails to review.")
    else:
        for camp in pending_campaigns:
            comp = db.query(Company).filter(Company.id == camp.company_id).first()
            with st.expander(f"Email for {comp.name if comp else 'Unknown'} (Score: {comp.match_score if comp else 'N/A'})"):
                camp.contact_email = st.text_input("To Email", value=camp.contact_email, key=f"to_{camp.id}")
                camp.subject = st.text_input("Subject", value=camp.subject, key=f"subj_{camp.id}")
                camp.body = st.text_area("Body", value=camp.body, height=250, key=f"body_{camp.id}")
                
                col1, col2 = st.columns(2)
                with col1:
                    if st.button("Save Changes", key=f"save_{camp.id}"):
                        db.commit()
                        st.success("Saved!")
                with col2:
                    if st.button("Approve & Send Now", key=f"send_{camp.id}"):
                        if modules["mailer"].send_email(camp.contact_email, camp.subject, camp.body):
                            camp.status = "Sent"
                            camp.date_sent = datetime.utcnow()
                            if comp: comp.status = "Emailed"
                            db.commit()
                            st.success("Sent!")
                            st.rerun()

# --- TAB 5: ALL ANALYSIS ---
with tab5:
    st.header("📊 View All Analysis")
    st.write("View the AI's research and match reasoning for any analyzed company, even if they scored below 60 and were rejected.")
    
    analyzed_comps = db.query(Company).filter(Company.status != "New").all()
    if not analyzed_comps:
        st.info("No companies have been analyzed yet.")
    else:
        options = {f"{c.name} (Score: {c.match_score} - {c.status})": c for c in analyzed_comps}
        selected_comp_name = st.selectbox("Select a company to view its detailed AI analysis:", list(options.keys()))
        
        if selected_comp_name:
            c = options[selected_comp_name]
            st.subheader(f"{c.name} Analysis Details")
            col1, col2 = st.columns(2)
            with col1:
                st.write(f"**Match Score:** {c.match_score}/100")
                st.write(f"**Status:** {c.status}")
                st.write(f"**Industry:** {c.industry}")
                st.write(f"**Company Size:** {c.company_size}")
                st.write(f"**Funding Stage:** {c.funding_stage}")
                st.write(f"**Remote:** {'Yes' if c.remote_opportunities else 'No'}")
            with col2:
                st.write(f"**Tech Stack:** {c.tech_stack}")
                st.write(f"**Hiring Signals:** {c.hiring_signals}")
                st.write(f"**HR Email:** {c.hr_email}")
                st.write(f"**Careers URL:** {c.careers_url}")
                st.write(f"**Website:** {c.website}")
                
            st.write("**AI Match Reasoning:**")
            st.info(c.match_reasoning)

# --- TAB 6: CRM ---
with tab6:
    st.header("🗄️ Raw CRM Database")
    comps = db.query(Company).all()
    if comps:
        df = pd.DataFrame([{
            "Name": c.name, "Score": c.match_score, "Status": c.status, 
            "Website": c.website, "Signals": c.hiring_signals, "Size": c.company_size
        } for c in comps])
        st.dataframe(df)
    
    db.close()
