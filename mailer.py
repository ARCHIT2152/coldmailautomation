import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, date
import logging
import config
from database import SessionLocal, OutreachCampaign

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class Mailer:
    def __init__(self):
        self.server = config.SMTP_SERVER
        self.port = config.SMTP_PORT
        self.email = config.SENDER_EMAIL
        self.password = config.SENDER_PASSWORD
        self.max_daily = config.MAX_EMAILS_PER_DAY

    def get_emails_sent_today(self, db_session) -> int:
        """Count how many emails have been sent today via the database."""
        today = date.today()
        count = db_session.query(OutreachCampaign).filter(
            OutreachCampaign.status == "Sent",
            # We cast the datetime to date in sqlite by comparing text or just fetching and filtering
            # For simplicity, we fetch all sent and filter in python if DB date functions vary
        ).all()
        
        sent_today = [c for c in count if c.date_sent and c.date_sent.date() == today]
        return len(sent_today)

    def send_email(self, to_email: str, subject: str, body: str) -> tuple[bool, str]:
        """Actually connects to SMTP and sends the email."""
        if not self.email or not self.password:
            logger.error("SMTP credentials not set in environment.")
            return False, "SMTP credentials (SENDER_EMAIL, SENDER_PASSWORD) not set in .env"

        msg = MIMEMultipart()
        msg['From'] = self.email
        msg['To'] = to_email
        msg['Subject'] = subject

        msg.attach(MIMEText(body, 'plain'))

        try:
            server = smtplib.SMTP(self.server, self.port)
            server.starttls()
            server.login(self.email, self.password)
            text = msg.as_string()
            server.sendmail(self.email, to_email, text)
            server.quit()
            logger.info(f"Email successfully sent to {to_email}")
            return True, "Success"
        except Exception as e:
            logger.error(f"Failed to send email to {to_email}: {e}")
            return False, str(e)

    def process_pending_campaigns(self):
        """Finds pending campaigns in DB and sends them, respecting daily limits."""
        db = SessionLocal()
        
        sent_today = self.get_emails_sent_today(db)
        if sent_today >= self.max_daily:
            logger.warning(f"Daily limit of {self.max_daily} reached. Aborting mail run.")
            db.close()
            return 0

        pending_campaigns = db.query(OutreachCampaign).filter(OutreachCampaign.status == "Pending").all()
        
        sent_count = 0
        for campaign in pending_campaigns:
            if sent_today + sent_count >= self.max_daily:
                logger.info("Reached daily limit during processing.")
                break
                
            logger.info(f"Sending email to {campaign.contact_email} (Campaign ID: {campaign.id})")
            success, error_msg = self.send_email(campaign.contact_email, campaign.subject, campaign.body)
            
            if success:
                campaign.status = "Sent"
                campaign.date_sent = datetime.utcnow()
                db.commit()
                sent_count += 1
            else:
                campaign.status = "Failed"
                db.commit()
                
        db.close()
        return sent_count

if __name__ == "__main__":
    mailer = Mailer()
    # Test connection logic without sending (would require real creds)
    print("Mailer initialized. Max daily:", mailer.max_daily)
