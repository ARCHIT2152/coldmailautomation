import gspread
from oauth2client.service_account import ServiceAccountCredentials
import pandas as pd
import logging
import os
import sqlite3

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# The scope defines the level of access we need
SCOPES = [
    'https://spreadsheets.google.com/feeds',
    'https://www.googleapis.com/auth/drive'
]

CREDENTIALS_FILE = 'credentials.json'

class GoogleSheetsSync:
    def __init__(self):
        self.client = None
        self._authenticate()

    def _authenticate(self):
        """Attempts to authenticate with Google Sheets API."""
        if not os.path.exists(CREDENTIALS_FILE):
            logger.warning(f"{CREDENTIALS_FILE} not found. Google Sheets Sync is disabled.")
            return
            
        try:
            creds = ServiceAccountCredentials.from_json_keyfile_name(CREDENTIALS_FILE, SCOPES)
            self.client = gspread.authorize(creds)
            logger.info("Successfully authenticated with Google Sheets.")
        except Exception as e:
            logger.error(f"Failed to authenticate with Google Sheets: {e}")
            self.client = None

    def is_configured(self):
        return self.client is not None

    def sync_database_to_sheet(self, spreadsheet_url: str, db_path: str = "crm_v2.db"):
        """
        Reads the SQLite database and pushes the 'companies' table to the Google Sheet.
        Replaces the entire first worksheet with the fresh data.
        """
        if not self.is_configured():
            return False, f"Missing {CREDENTIALS_FILE}."

        try:
            # 1. Read SQLite DB into a Pandas DataFrame
            conn = sqlite3.connect(db_path)
            df = pd.read_sql_query("SELECT * FROM companies", conn)
            conn.close()

            # Ensure all data is stringifiable (gspread doesn't like complex types/NaNs)
            df = df.fillna("")
            df = df.astype(str)

            # 2. Open the Google Sheet by URL
            sheet = self.client.open_by_url(spreadsheet_url)
            worksheet = sheet.get_worksheet(0) # Get the first tab

            # 3. Clear existing data and upload new data
            worksheet.clear()
            worksheet.update([df.columns.values.tolist()] + df.values.tolist())
            
            logger.info(f"Successfully synced {len(df)} rows to Google Sheets.")
            return True, f"Successfully synced {len(df)} companies!"

        except gspread.exceptions.SpreadsheetNotFound:
            return False, "Spreadsheet not found. Did you share it with your Service Account email?"
        except gspread.exceptions.APIError as e:
            return False, f"Google API Error: {e}"
        except Exception as e:
            return False, f"Unexpected error during sync: {e}"

if __name__ == "__main__":
    # Test script
    sync = GoogleSheetsSync()
    if sync.is_configured():
        print("Ready to sync!")
    else:
        print("Missing credentials.")
