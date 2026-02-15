import os
import json
import base64
import datetime
import requests
from dotenv import load_dotenv
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
import google.generativeai as genai

# Load environment variables
load_dotenv()

# Constants
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

def get_gmail_service():
    """Authenticate and return the Gmail service."""
    creds = None
    token_json = os.getenv('GMAIL_TOKEN_JSON')

    if token_json:
        try:
            creds_data = json.loads(token_json)
            creds = Credentials.from_authorized_user_info(creds_data, SCOPES)
        except json.JSONDecodeError:
            print("Error: GMAIL_TOKEN_JSON is not valid JSON. Please ensure it is a valid JSON object string.")
            return None

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as e:
                print(f"Error refreshing token: {e}")
                return None
        else:
            if creds and creds.expired and not creds.refresh_token:
                 print("Error: Token is expired and no refresh_token found in GMAIL_TOKEN_JSON. Please generate a new token with offline access (including a refresh_token).")
                 return None

            # Fallback to local flow if credentials.json exists (for local setup)
            if os.path.exists('credentials.json'):
                try:
                    flow = InstalledAppFlow.from_client_secrets_file(
                        'credentials.json', SCOPES)
                    creds = flow.run_local_server(port=0)
                    # Print the token so the user can save it to env vars
                    print("Generated Token JSON (save this to GMAIL_TOKEN_JSON env var):")
                    print(creds.to_json())
                except Exception as e:
                    print(f"Error during local auth flow: {e}")
                    return None
            else:
                 print("No valid credentials found. Please set GMAIL_TOKEN_JSON or provide credentials.json.")
                 return None

    return build('gmail', 'v1', credentials=creds)

def fetch_emails():
    """Fetch unread emails from the last 24 hours with specific keywords."""
    service = get_gmail_service()
    if not service:
        print("Gmail service not available.")
        return []

    # Calculate query for last 24 hours
    # 'newer_than:1d' works well in Gmail search query
    query = 'is:unread newer_than:1d (subject:Statement OR subject:Invoice OR subject:Due OR "Statement" OR "Invoice" OR "Due")'

    try:
        results = service.users().messages().list(userId='me', q=query).execute()
        messages = results.get('messages', [])

        email_data = []
        for message in messages:
            msg = service.users().messages().get(userId='me', id=message['id']).execute()

            # Extract body
            body = ""
            html_body = ""
            if 'parts' in msg['payload']:
                for part in msg['payload']['parts']:
                    if part['mimeType'] == 'text/plain':
                        data = part['body'].get('data')
                        if data:
                            body = base64.urlsafe_b64decode(data).decode()
                    elif part['mimeType'] == 'text/html':
                         data = part['body'].get('data')
                         if data:
                             html_body = base64.urlsafe_b64decode(data).decode()

                # Use plain text if available, otherwise use HTML
                if not body and html_body:
                    body = html_body

                # If still no body, check if payload has body directly (simple message)
                if not body and 'body' in msg['payload']:
                     data = msg['payload']['body'].get('data')
                     if data:
                         body = base64.urlsafe_b64decode(data).decode()

            else:
                 data = msg['payload']['body'].get('data')
                 if data:
                     body = base64.urlsafe_b64decode(data).decode()

            if body:
                email_data.append(body)

        return email_data

    except Exception as e:
        print(f"An error occurred fetching emails: {e}")
        return []

def analyze_with_gemini(email_content):
    """Analyze email content with Gemini to extract bill details."""
    api_key = os.getenv('GEMINI_API_KEY')
    if not api_key:
        print("Gemini API Key not set.")
        return None

    # Configure each time to ensure we pick up the latest env var
    genai.configure(api_key=api_key)

    model = genai.GenerativeModel('gemini-1.5-flash')

    prompt = f"""
    Analyze the following email content and extract:
    1. Biller Name
    2. Amount due (with currency symbol if available)
    3. Due Date (format: YYYY-MM-DD)

    Return the result in valid JSON format with keys: 'biller', 'amount', 'due_date'.
    If any field is missing, set it to null. Do not include markdown formatting (like ```json) in the response.

    Email Content:
    {email_content}
    """

    try:
        response = model.generate_content(prompt)
        text = response.text
        # Clean up JSON string if it contains markdown formatting
        if text.startswith('```json'):
            text = text[7:]
        if text.startswith('```'):
            text = text[3:]
        if text.endswith('```'):
            text = text[:-3]

        text = text.strip()
        data = json.loads(text)
        return data
    except Exception as e:
        print(f"Error analyzing with Gemini: {e}")
        return None

def send_telegram(message):
    """Send a message via Telegram."""
    bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
    chat_id = os.getenv('TELEGRAM_CHAT_ID')

    if not bot_token or not chat_id:
        print("Telegram credentials not set. Skipping notification.")
        return

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "Markdown",
        "disable_web_page_preview": True
    }

    try:
        response = requests.post(url, json=payload)
        if response.status_code != 200:
            print(f"Failed to send Telegram message: {response.text}")
        else:
            print("Telegram notification sent successfully.")
    except Exception as e:
        print(f"Error sending Telegram message: {e}")

def main():
    print("Starting Rybot...")
    emails = fetch_emails()
    print(f"Found {len(emails)} potential bill emails.")

    today = datetime.date.today()
    target_date = today + datetime.timedelta(days=3)

    # Check for Test Mode
    test_mode = os.environ.get('RYBOT_TEST_MODE', 'false').lower() == 'true'

    print(f"Today: {today}, Checking for Due Date: {target_date}")
    if test_mode:
        print("⚠️ TEST MODE ENABLED: Will alert on ALL found bills regardless of due date.")

    for email_body in emails:
        data = analyze_with_gemini(email_body)
        if data:
            print(f"Extracted data: {data}")
            due_date_str = data.get('due_date')

            if due_date_str:
                try:
                    due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()

                    if due_date == target_date or test_mode:
                        biller = data.get('biller') or "Unknown Biller"
                        amount = data.get('amount') or "Unknown Amount"

                        prefix = "[TEST MODE] " if test_mode else ""

                        message = (
                            f"{prefix}*Bill Payment Reminder* 🚨\n\n"
                            f"*Biller:* {biller}\n"
                            f"*Amount:* {amount}\n"
                            f"*Due Date:* {due_date_str}\n"
                        )
                        send_telegram(message)
                    else:
                        print(f"Bill from {data.get('biller')} not due in exactly 3 days (Due: {due_date_str}). Skipping.")
                except ValueError:
                    print(f"Could not parse date: {due_date_str}")
        else:
            print("Failed to analyze email.")

if __name__ == "__main__":
    main()
