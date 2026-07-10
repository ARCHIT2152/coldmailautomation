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
import google_sync

importlib.reload(config)
importlib.reload(database)
importlib.reload(discovery)
importlib.reload(researcher)
importlib.reload(matcher)
importlib.reload(generator)
importlib.reload(mailer)
importlib.reload(google_sync)

from database import SessionLocal, Company, OutreachCampaign, init_db
from discovery import CompanyDiscoverer
from researcher import CompanyResearcher
from matcher import Matcher
from generator import EmailGenerator
from mailer import Mailer
from google_sync import GoogleSheetsSync

# Initialize DB (creates crm_v2.db if missing)
init_db()

st.set_page_config(page_title="AI Startup Discovery", page_icon="🤖", layout="wide")

if "api_call_log" not in st.session_state:
    st.session_state.api_call_log = []

def get_db():
    db = SessionLocal()
    try:
        return db
    except Exception as e:
        st.error(f"Database error: {e}")
        return None

def render_google_sync(key_prefix):
    st.divider()
    st.subheader("🔄 Google Sheets Sync")
    
    saved_url = getattr(config, "GOOGLE_SHEET_URL", "")
    if saved_url:
        st.write("Pushing to your saved Google Sheet.")
        # Only show the input if they expand a section
        with st.expander("Change Target Google Sheet"):
            sheet_url = st.text_input("Google Sheet URL", value=saved_url, key=f"sheet_url_{key_prefix}")
    else:
        st.write("Push this entire database to a Google Sheet automatically.")
        sheet_url = st.text_input("Google Sheet URL", placeholder="https://docs.google.com/...", key=f"sheet_url_{key_prefix}")
    
    # Use saved_url if sheet_url is empty because the expander is closed
    final_url = sheet_url if 'sheet_url' in locals() and sheet_url else saved_url

    if st.button("Sync Now", key=f"sync_btn_{key_prefix}"):
        if not final_url:
            st.warning("Please enter a valid Google Sheet URL.")
        else:
            # Save it to .env if it's new
            if final_url != saved_url:
                import dotenv
                env_file = dotenv.find_dotenv()
                if not env_file:
                    env_file = ".env"
                dotenv.set_key(env_file, "GOOGLE_SHEET_URL", final_url)
                importlib.reload(config)
                
            with st.spinner("Authenticating & Syncing to Google Sheets..."):
                try:
                    sync_tool = GoogleSheetsSync()
                    success, message = sync_tool.sync_database_to_sheet(final_url)
                    if success:
                        st.success(message)
                    else:
                        st.error(message)
                        if "Missing credentials.json" in message:
                            st.info("Please generate a Service Account in Google Cloud, download the key as 'credentials.json', place it in this folder, and ensure you shared the spreadsheet with the service account email.")
                except Exception as e:
                    st.error(f"Sync failed: {e}")
                    
    if final_url:
        st.link_button("Open Google Sheet ↗", final_url)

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

tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs(["Top 20 Startups", "1. Discover", "2. Run AI Analysis", "3. Review & Mail", "All Analysis", "Raw CRM Database", "🔄 Follow-Ups"])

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
        # Batch Email Generation UI
        scored_comps = [c for c in top_comps if c.status == "Scored"]
        if scored_comps:
            st.markdown("### ✍️ Batch Generate Emails")
            options = {c.name: c for c in scored_comps}
            selected_names = st.multiselect("Select companies to write cold emails for:", list(options.keys()))
            if st.button("Generate Selected Emails", type="primary"):
                if not selected_names:
                    st.warning("Please select at least one company.")
                else:
                    selected_comps_to_gen = [options[name] for name in selected_names]
                    progress_bar = st.progress(0)
                    rate_limit_placeholder = st.empty()
                    import time
                    
                    for i, comp in enumerate(selected_comps_to_gen):
                        # --- PROACTIVE RATE LIMITER ---
                        current_time = time.time()
                        st.session_state.api_call_log = [t for t in st.session_state.api_call_log if current_time - t < 60]
                        used = len(st.session_state.api_call_log)
                        limit = getattr(config, 'GEMINI_RPM_LIMIT', 15)
                        remaining = limit - used
                        
                        if remaining >= 6:
                            rate_limit_placeholder.success(f"⚡ Gemini API: {used}/{limit} req/min · {remaining} left")
                        elif remaining > 2:
                            rate_limit_placeholder.warning(f"⚡ Gemini API: {used}/{limit} req/min · {remaining} left (Slowing down soon...)")
                        else:
                            rate_limit_placeholder.error(f"⚡ Gemini API: {used}/{limit} req/min · {remaining} left (Limit reached, pausing...)")
                            
                        if remaining <= 2 and used > 0:
                            oldest_call = st.session_state.api_call_log[0]
                            sleep_time = int(60 - (current_time - oldest_call)) + 1
                            if sleep_time > 0:
                                for s in range(sleep_time, 0, -1):
                                    rate_limit_placeholder.error(f"⏳ Pacing requests to avoid hitting the limit — resuming in {s}s")
                                    time.sleep(1)
                                rate_limit_placeholder.success("⚡ Resuming...")
                                current_time = time.time()
                                st.session_state.api_call_log = [t for t in st.session_state.api_call_log if current_time - t < 60]

                        # ------------------------------
                        
                        with st.spinner(f"Writing email for {comp.name}..."):
                            email_data = modules["generator"].generate_emails(comp.name, comp.description, comp.match_reasoning)
                            
                            # Log the call immediately
                            st.session_state.api_call_log.append(time.time())
                            used = len(st.session_state.api_call_log)
                            remaining = limit - used
                            if remaining >= 6:
                                rate_limit_placeholder.success(f"⚡ Gemini API: {used}/{limit} req/min · {remaining} left")
                            elif remaining > 2:
                                rate_limit_placeholder.warning(f"⚡ Gemini API: {used}/{limit} req/min · {remaining} left")
                            else:
                                rate_limit_placeholder.error(f"⚡ Gemini API: {used}/{limit} req/min · {remaining} left")
                            
                            if "error" in email_data:
                                st.error(f"Failed to generate email for {comp.name}: {email_data['error']}")
                                break  # Stop batch generation if we hit a hard API limit
                                
                            campaign = OutreachCampaign(
                                company_id=comp.id, contact_email=comp.hr_email or "unknown@email.com",
                                subject=email_data["subject"], body=email_data["body"], linkedin_message=email_data["linkedin_message"]
                            )
                            db.add(campaign)
                            comp.status = "Generated"
                            db.commit()
                        progress_bar.progress((i + 1) / len(selected_comps_to_gen))
                        
                    if "error" not in email_data:
                        st.success("Emails generated successfully! Go to the 'Review & Mail' tab.")
                        time.sleep(1.5)
                        st.rerun()
                    
        st.divider()
        st.markdown("### 📊 Top Startups Breakdown")
        
        for c in top_comps:
            with st.expander(f"⭐ {int(c.match_score)}/100 | {c.name} ({c.status})"):
                col1, col2 = st.columns(2)
                with col1:
                    st.write(f"**Website:** {c.website}")
                    st.write(f"**Hiring Probability:** {c.hiring_signals}") 
                    st.write(f"**Industry:** {c.industry}")
                    st.write(f"**Size/Funding:** {c.company_size} | {c.funding_stage}")
                with col2:
                    st.write(f"**Why it matches:** {c.match_reasoning}")
                    st.write(f"**Remote:** {'Yes' if c.remote_opportunities else 'No'}")
                    if c.status == "Scored":
                        if st.button(f"Generate Email for {c.name}", key=f"gen_{c.id}"):
                            with st.spinner("Generating email..."):
                                email_data = modules["generator"].generate_emails(c.name, c.description, c.match_reasoning)
                                
                                if "error" in email_data:
                                    st.error(f"API Error: {email_data['error']}")
                                else:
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
    st.write("Find new startups to add to your CRM.")
    
    discovery_method = st.radio("Choose Discovery Method:", ["Live Job Search (SerpApi)", "AI Memory Search (Gemini)"])
    
    if discovery_method == "Live Job Search (SerpApi)":
        st.info("Searches Google Jobs in real-time to find companies actively hiring interns right now.")
        col1, col2 = st.columns(2)
        serp_query = col1.text_input("Job Search Query", value="AI Machine Learning Intern")
        serp_loc = col2.text_input("Location", value="India")
        
        user_serp_key = ""
        if not config.SERPAPI_KEY:
            user_serp_key = st.text_input("SerpApi Key (Get from serpapi.com)", type="password")
            
        if st.button("Run Live Search"):
            api_key_to_use = config.SERPAPI_KEY or user_serp_key
            if not api_key_to_use:
                st.error("Please provide a SerpApi key.")
            else:
                with st.spinner("Searching Google Jobs via SerpApi..."):
                    results = modules["discoverer"].run_serpapi_discovery(serp_query, serp_loc, api_key_to_use)
                    if results:
                        added_count = 0
                        for r in results:
                            exists = db.query(Company).filter(Company.name == r['name']).first()
                            if not exists:
                                new_comp = Company(name=r['name'], website=r['website'], linkedin_url=r.get('job_post_url'), status="New")
                                db.add(new_comp)
                                added_count += 1
                        db.commit()
                        st.success(f"Discovered {len(results)} active jobs. Added {added_count} new startups to CRM.")
                        st.dataframe(pd.DataFrame(results))
                    else:
                        st.warning("No jobs found or API error.")
        
        render_google_sync("tab2_serp")

    else:
        st.info("Asks Gemini to brainstorm a list of Indian AI startups from its training data.")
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
        
        render_google_sync("tab2_gemini")

# --- TAB 3: RUN AI ANALYSIS ---
with tab3:
    st.header("🧠 Research & Match")
    st.write("Scrape websites, detect hiring signals, and calculate Match Score (Discard < 60).")
    
    new_comps = db.query(Company).filter(Company.status.in_(["New", "Rejected"])).all()
    if not new_comps:
        st.info("No 'New' or 'Rejected' companies to analyze.")
    else:
        st.write(f"Found {len(new_comps)} companies ready for analysis.")
        
        # Apollo API Key Section
        saved_apollo = getattr(config, "APOLLO_API_KEY", "")
        if saved_apollo:
            st.success("Apollo API connected for Tier-2 Email Fallback.")
            with st.expander("Update Apollo API Key"):
                user_apollo = st.text_input("Apollo API Key", value=saved_apollo, type="password")
        else:
            st.info("Optional: Enter Apollo.io API Key to find emails if web crawling fails.")
            user_apollo = st.text_input("Apollo API Key", type="password")
            
        # Allow user to select which companies to analyze
        options = {c.name: c for c in new_comps}
        selected_names = st.multiselect("Select companies to analyze:", list(options.keys()), default=list(options.keys()))
        
        if st.button("Analyze Selected Companies"):
            # Save Apollo Key if new
            final_apollo = user_apollo if 'user_apollo' in locals() and user_apollo else saved_apollo
            if final_apollo and final_apollo != saved_apollo:
                import dotenv
                env_file = dotenv.find_dotenv()
                if not env_file: env_file = ".env"
                dotenv.set_key(env_file, "APOLLO_API_KEY", final_apollo)
                importlib.reload(config)
                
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
                    error_msg = str(e)
                    if "ResourceExhausted" in error_msg or "429" in error_msg or "Quota" in error_msg:
                        st.error("🛑 **Gemini API Rate Limit / Quota Exhausted!**\n\nYou are on the Gemini Free Tier, which limits requests to **15 RPM (Requests Per Minute)** and **1,500 RPD (Requests Per Day)**. \n\n**To resolve this:**\n1. Wait 60 seconds and try again.\n2. Select fewer startups to analyze at once (e.g. 1 or 2 at a time).\n3. Upgrade to a paid plan on Google AI Studio to increase your rate limits.")
                    else:
                        st.error(f"Analysis failed: {e}")

# --- TAB 4: REVIEW & MAIL ---
with tab4:
    st.header("✉️ Review & Approve Emails")
    
    all_comps = db.query(Company).order_by(Company.name).all()
    
    if not all_comps:
        st.info("Your database is empty. Go discover some startups first!")
    else:
        st.markdown("### 🔍 Select Company to Review")
        
        # Build options dictionary for ALL companies
        options = {}
        for comp in all_comps:
            status_emoji = "✅" if comp.status == "Emailed" else ("✍️" if comp.status == "Generated" else "⏳")
            label = f"{status_emoji} {comp.name} (Status: {comp.status})"
            options[label] = comp
                
        selected_label = st.selectbox("Select any company from your database:", list(options.keys()))
        
        if selected_label:
            comp = options[selected_label]
            camp = db.query(OutreachCampaign).filter(OutreachCampaign.company_id == comp.id).first()
            
            # Beautiful intel display
            st.markdown("---")
            st.markdown("#### 🎯 Contact Detection")
            col1, col2 = st.columns(2)
            with col1:
                st.info(f"**👤 HR Email:**  \n{comp.hr_email if comp.hr_email else '⚠️ Not detected (Update below)'}")
            with col2:
                st.info(f"**💼 Careers Page:**  \n{comp.careers_url if comp.careers_url else '⚠️ Not detected'}")
                
            st.markdown("#### ✍️ Edit & Send")
            
            if not camp:
                st.warning("No email draft exists for this company yet.")
                if st.button("✨ Generate AI Draft Now", type="primary"):
                    with st.spinner("Generating email..."):
                        email_data = modules["generator"].generate_emails(comp.name, comp.description, comp.match_reasoning)
                        if "error" in email_data:
                            st.error(f"API Error: {email_data['error']}")
                        else:
                            new_camp = OutreachCampaign(
                                company_id=comp.id, contact_email=comp.hr_email or "unknown@email.com",
                                subject=email_data["subject"], body=email_data["body"], linkedin_message=email_data["linkedin_message"]
                            )
                            db.add(new_camp)
                            comp.status = "Generated"
                            db.commit()
                            st.rerun()
            else:
                with st.container(border=True):
                    camp.contact_email = st.text_input("To Email", value=camp.contact_email, key=f"to_{camp.id}")
                    camp.subject = st.text_input("Subject", value=camp.subject, key=f"subj_{camp.id}")
                    camp.body = st.text_area("Body", value=camp.body, height=250, key=f"body_{camp.id}")
                    
                    col1, col2 = st.columns([1, 4])
                    with col1:
                        if st.button("Save Changes", key=f"save_{camp.id}", use_container_width=True):
                            db.commit()
                            st.success("Saved!")
                    with col2:
                        if st.button("🚀 Approve & Send Now", key=f"send_{camp.id}", type="primary", use_container_width=True):
                            success, error_msg = modules["mailer"].send_email(camp.contact_email, camp.subject, camp.body)
                            if success:
                                camp.status = "Sent"
                                camp.date_sent = datetime.utcnow()
                                if comp: comp.status = "Emailed"
                                db.commit()
                                st.success("Email Sent Successfully!")
                                time.sleep(1.5)
                                st.rerun()
                            else:
                                st.error(f"Failed to send email: {error_msg}")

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
        
        render_google_sync("tab6_main")
    
    db.close()

# --- TAB 7: FOLLOW-UPS ---
with tab7:
    st.header("🔄 Automated Follow-Ups (Drip Campaigns)")
    st.write("Manage sent campaigns, mark replies, and automatically generate polite follow-ups for emails sent > 4 days ago.")
    
    sent_campaigns = db.query(OutreachCampaign).filter(OutreachCampaign.status == "Sent").all()
    
    if not sent_campaigns:
        st.info("No sent campaigns found yet.")
    else:
        st.subheader("📬 Active Sent Campaigns")
        
        # Display campaigns that haven't been replied to
        active_camps = [c for c in sent_campaigns if not c.is_replied]
        replied_camps = [c for c in sent_campaigns if c.is_replied]
        
        col1, col2 = st.columns(2)
        with col1:
            st.metric("Awaiting Reply", len(active_camps))
        with col2:
            st.metric("Total Replies Marked", len(replied_camps))
            
        st.markdown("---")
        
        # List Active Campaigns to mark as replied
        st.markdown("#### Mark Replies")
        st.write("If someone replied to your email, click 'Mark as Replied' so the system stops sending follow-ups.")
        
        for camp in active_camps:
            comp = db.query(Company).filter(Company.id == camp.company_id).first()
            days_since_sent = (datetime.utcnow() - camp.date_sent).days if camp.date_sent else 0
            
            with st.expander(f"Email to {comp.name if comp else 'Unknown'} (Sent {days_since_sent} days ago)"):
                st.write(f"**To:** {camp.contact_email}")
                st.write(f"**Subject:** {camp.subject}")
                
                if st.button("✅ Mark as Replied", key=f"replied_{camp.id}"):
                    camp.is_replied = True
                    db.commit()
                    st.success(f"Marked {comp.name} as replied!")
                    time.sleep(1)
                    st.rerun()
                    
        st.markdown("---")
        
        # Pending Follow-Ups
        st.markdown("#### ⏳ Due for Follow-Up")
        
        due_camps = [c for c in active_camps if c.date_sent and (datetime.utcnow() - c.date_sent).days >= 4 and c.follow_up_1_status == "Pending"]
        
        if not due_camps:
            st.info("No follow-ups are due yet. Emails must be sent at least 4 days ago.")
        else:
            st.warning(f"Found {len(due_camps)} campaigns that are 4+ days old and need a follow-up!")
            
            options = {f"{db.query(Company).filter(Company.id == c.company_id).first().name} (Sent {(datetime.utcnow() - c.date_sent).days} days ago)": c for c in due_camps}
            selected_label = st.selectbox("Select a due campaign to draft follow-up:", list(options.keys()))
            
            if selected_label:
                camp = options[selected_label]
                comp = db.query(Company).filter(Company.id == camp.company_id).first()
                
                # Check if follow up body exists
                if not camp.follow_up_1_body:
                    if st.button("✨ Generate AI Follow-Up Draft", type="primary"):
                        with st.spinner("Generating follow-up draft..."):
                            fu_data = modules["generator"].generate_follow_up(comp.name, camp.body)
                            if "error" in fu_data:
                                st.error(fu_data["error"])
                            else:
                                camp.follow_up_1_body = fu_data.get("body", "")
                                db.commit()
                                st.rerun()
                else:
                    st.write("**Original Subject:**", camp.subject)
                    new_subject = st.text_input("Follow-Up Subject (Prepends Re:)", value=f"Re: {camp.subject}", key=f"fu_subj_{camp.id}")
                    fu_body = st.text_area("Follow-Up Body", value=camp.follow_up_1_body, height=150, key=f"fu_body_{camp.id}")
                    
                    col1, col2 = st.columns([1, 4])
                    with col1:
                        if st.button("Save Draft", key=f"save_fu_{camp.id}", use_container_width=True):
                            camp.follow_up_1_body = fu_body
                            db.commit()
                            st.success("Saved!")
                    with col2:
                        if st.button("🚀 Approve & Send Follow-Up", key=f"send_fu_{camp.id}", type="primary", use_container_width=True):
                            success, error_msg = modules["mailer"].send_email(camp.contact_email, new_subject, fu_body)
                            if success:
                                camp.follow_up_1_status = "Sent"
                                camp.follow_up_1_date = datetime.utcnow()
                                db.commit()
                                st.success("Follow-Up Sent Successfully!")
                                time.sleep(1.5)
                                st.rerun()
                            else:
                                st.error(f"Failed to send: {error_msg}")
