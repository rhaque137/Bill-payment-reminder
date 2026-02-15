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
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')

# Configure Gemini
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

def get_gmail_service():
    """Authenticate and return the Gmail service."""
    creds = None
    token_json = os.getenv('GMAIL_TOKEN_JSON')

    if token_json:
        try:
            creds_data = json.loads(token_json)
            creds = Credentials.from_authorized_user_info(creds_data, SCOPES)
        except json.JSONDecodeError:
            print("Error decoding GMAIL_TOKEN_JSON.")
            return None

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as e:
                print(f"Error refreshing token: {e}")
                return None
        else:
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
            if 'parts' in msg['payload']:
                for part in msg['payload']['parts']:
                    if part['mimeType'] == 'text/plain':
                        data = part['body'].get('data')
                        if data:
                            body = base64.urlsafe_b64decode(data).decode()
                            break
                    elif part['mimeType'] == 'text/html':
                         # If plain text not found yet, maybe use html part (simplified)
                         # Ideally we prefer plain text, but if only HTML exists...
                         pass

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
    if not GEMINI_API_KEY:
        print("Gemini API Key not set.")
        return None

    model = genai.GenerativeModel('gemini-1.5-flash')

    prompt = f"""
    Analyze the following email content and extract:
    1. Biller Name
    2. Amount due (with currency symbol if available)
    3. Due Date (format: YYYY-MM-DD)
    4. Payment Link (URL, if found)

    Return the result in valid JSON format with keys: 'biller', 'amount', 'due_date', 'payment_link'.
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
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram credentials not set. Skipping notification.")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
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
    print("Starting Project Sentry-Pay...")
    emails = fetch_emails()
    print(f"Found {len(emails)} potential bill emails.")

    today = datetime.date.today()
    target_date = today + datetime.timedelta(days=3)
    print(f"Today: {today}, Checking for Due Date: {target_date}")

    for email_body in emails:
        data = analyze_with_gemini(email_body)
        if data:
            print(f"Extracted data: {data}")
            due_date_str = data.get('due_date')

            if due_date_str:
                try:
                    due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()

                    if due_date == target_date:
                        biller = data.get('biller') or "Unknown Biller"
                        amount = data.get('amount') or "Unknown Amount"
                        payment_link = data.get('payment_link')

                        if not payment_link:
                             payment_link = f"https://www.google.com/search?q=pay+{biller.replace(' ', '+')}"

                        message = (
                            f"*Bill Payment Reminder* 🚨\n\n"
                            f"**Biller:** {biller}\n"
                            f"**Amount:** {amount}\n"
                            f"**Due Date:** {due_date_str}\n\n"
                            f"[Pay Now]({payment_link})"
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
