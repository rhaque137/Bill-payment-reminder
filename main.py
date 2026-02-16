import os
import json
import base64
import datetime
import requests
import re
import html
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

def clean_html(raw_html):
    """Remove HTML tags and clean up whitespace."""
    cleanr = re.compile('<.*?>')
    cleantext = re.sub(cleanr, ' ', raw_html)
    cleantext = html.unescape(cleantext) # Decode &amp; etc
    # Collapse multiple spaces/newlines
    cleantext = re.sub(r'\s+', ' ', cleantext).strip()
    return cleantext

def get_gmail_service():
    """Authenticate and return the Gmail service."""
    creds = None
    token_json = os.getenv('GMAIL_TOKEN_JSON')

    if token_json:
        try:
            creds_data = json.loads(token_json)
            # Check for required fields and debug if missing
            required_fields = ['client_id', 'client_secret', 'refresh_token']
            missing = [f for f in required_fields if f not in creds_data]
            if missing:
                print(f"DEBUG: Token JSON exists but missing fields: {missing}")
                print(f"DEBUG: Keys found: {list(creds_data.keys())}")
                if 'installed' in creds_data:
                    print("DEBUG: Looks like you pasted credentials.json instead of token.json")
            
            creds = Credentials.from_authorized_user_info(creds_data, SCOPES)
        except json.JSONDecodeError:
            print("Error decoding GMAIL_TOKEN_JSON.")
            return None
        except ValueError as ve:
             print(f"Error creating credentials from token info: {ve}")
             return None

    # Fallback: Check for token.json file if no env var or if it failed (implicit in logic if we want, but let's keep it simple: if env var didn't produce creds)
    if not creds and os.path.exists('token.json'):
        print("Attempting to load from local token.json file...")
        try:
            creds = Credentials.from_authorized_user_info(json.load(open('token.json')), SCOPES)
            print("Successfully loaded credentials from token.json")
        except Exception as e:
            print(f"Failed to load from token.json: {e}")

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
    """Fetch unread emails from the last 7 days with specific keywords."""
    service = get_gmail_service()
    if not service:
        print("Gmail service not available.")
        return []

    # Calculate query for last 60 days as requested
    # Updated to specifically target user's vendors
    # Removed 'is:unread' to ensure we find all relevant emails during testing
    query = 'newer_than:60d (Enbridge OR Bell OR "City of Milton" OR "City of Toronto" OR "Milton Hydro" OR subject:Statement OR subject:Invoice OR subject:Due)'

    try:
        results = service.users().messages().list(userId='me', q=query).execute()
        messages = results.get('messages', [])

        email_data = []
        for message in messages:
            msg = service.users().messages().get(userId='me', id=message['id']).execute()

            # Extract Subject and Sender
            headers = msg['payload'].get('headers', [])
            subject = next((h['value'] for h in headers if h['name'] == 'Subject'), "No Subject")
            sender = next((h['value'] for h in headers if h['name'] == 'From'), "Unknown Sender")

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
                # But prefer HTML if it's the only source, just clean it
                if not body and html_body:
                    body = clean_html(html_body)

                # If still no body, check if payload has body directly (simple message)
                if not body and 'body' in msg['payload']:
                     data = msg['payload'].get('body', {}).get('data')
                     if data:
                         decoded = base64.urlsafe_b64decode(data).decode()
                         # It might be HTML if mimetype says so
                         if msg['payload'].get('mimeType') == 'text/html':
                             body = clean_html(decoded)
                         else:
                             body = decoded

            else:
                 data = msg['payload'].get('body', {}).get('data')
                 if data:
                     decoded = base64.urlsafe_b64decode(data).decode()
                     if msg['payload'].get('mimeType') == 'text/html':
                         body = clean_html(decoded)
                     else:
                         body = decoded

            if body:
                email_data.append({'subject': subject, 'body': body, 'sender': sender})

        return email_data

    except Exception as e:
        print(f"An error occurred fetching emails: {e}")
        return []

def extract_amount_regex(text):
    """Fallback: Find the largest dollar amount in the text."""
    # Look for $XX.XX or $XX,XXX.XX or just $XX (integer)
    # Also look for "Total: XX.XX" without $
    patterns = [
        r'\$\s?([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?)', # $1,234.56 or $123
        r'(?:Total|Amount|Balance|Due)\s*(?:\:)?\s*(\$?\d+(?:,\d{3})*(?:\.\d{2})?)', # Total: 50.00
    ]
    
    found_amounts = []
    for p in patterns:
        matches = re.findall(p, text, re.IGNORECASE)
        for m in matches:
             # Clean up match (remove $ if captured in group 2, etc)
             clean_m = m.replace('$', '').replace(',', '')
             try:
                 val = float(clean_m)
                 # Filter out unlikely years (e.g. 2024, 2025, 2026 appearing as amounts)
                 # Unless it has a decimal point, 2026 is likely a year. 
                 # Heuristic: If it's exactly 4 digits and integer, skip if it matches current/next year
                 if val in [2024.0, 2025.0, 2026.0, 2027.0] and '.' not in m:
                     continue
                 found_amounts.append(val)
             except:
                 pass

    if found_amounts:
        print(f"DEBUG: Regex found amounts: {found_amounts}")
        return max(found_amounts)
    
    return None

def extract_date_regex(text):
    """Fallback: Find dates in common formats."""
    # Matches: Jan 1, 2024 | January 1, 2024 | 01/01/2024 | 2024-01-01
    date_patterns = [
        r'(\b\d{4}-\d{2}-\d{2}\b)', # YYYY-MM-DD
        r'(\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s\d{1,2},?\s\d{4})' # Month DD, YYYY
    ]
    
    for pattern in date_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1)
    return None

def parse_date_smart(date_str):
    """Try to parse a date string into YYYY-MM-DD."""
    if not date_str:
        return None
    
    formats = [
        "%Y-%m-%d",       # 2026-02-04
        "%b %d, %Y",      # Jan 1, 2026
        "%B %d, %Y",      # January 1, 2026
        "%b. %d, %Y",     # Jan. 1, 2026
        "%d %b %Y",       # 1 Jan 2026
    ]
    
    # Pre-clean the date string
    # Replace "Feb.04" with "Feb 04"
    clean_str = re.sub(r'([a-zA-Z]+)\.(\d+)', r'\1 \2', date_str)
    # Ensure space after comma
    clean_str = clean_str.replace(',', ', ')
    # Collapse spaces
    clean_str = re.sub(r'\s+', ' ', clean_str).strip()

    for fmt in formats:
        try:
            return datetime.datetime.strptime(clean_str, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None # Failed to parse

def analyze_with_gemini(email_content):
    """Analyze email content with Gemini to extract bill details."""
    api_key = os.getenv('GEMINI_API_KEY')
    if not api_key:
        print("Gemini API Key not set.")
        return None

    # Configure each time to ensure we pick up the latest env var
    genai.configure(api_key=api_key)

    # List of models to try in order of preference
    candidate_models = [
        'gemini-2.0-flash-lite', # Fast, low cost/free tier
        'gemini-1.5-flash',      # Very capable, good fallback
        'gemini-1.5-pro',        # High reasoning, slower/more expensive
    ]

    prompt = f"""
    Analyze the following email content and strictly extract bill payment details.

    Known Vendors (prioritize finding these):
    - Enbridge
    - Bell Canada
    - National Bank (NBC)
    - City of Milton
    - City of Toronto
    - Milton Hydro

    Extract:
    1. Biller Name (Normalize to one of the Known Vendors if applicable)
    2. Amount due (Extract the primary dollar amount. Can be 'Total Due', 'amount to be charged', 'Balance', or 'Credit').
    3. Due Date (format: YYYY-MM-DD. If strictly missing year, infer from current date context).

    Return the result in valid JSON format with keys: 'biller', 'amount', 'due_date'.
    If any field is missing, set it to null. 
    Do not include markdown formatting (like ```json) in the response.

    Email Content:
    {email_content}
    """

    data_json = None
    
    for model_name in candidate_models:
        print(f"Attempting to use model: {model_name}")
        model = genai.GenerativeModel(model_name)

        try:
            response = model.generate_content(prompt)
            data = response.text
            # Clean up JSON string if it contains markdown formatting
            if data.startswith('```json'):
                data = data[7:]
            if data.startswith('```'):
                data = data[3:]
            if data.endswith('```'):
                data = data[:-3]

            data = data.strip()
            data_json = json.loads(data)
            break # Success, exit loop
        
        except Exception as e:
            print(f"Model {model_name} failed: {e}")
            if "429" in str(e) or "quota" in str(e).lower():
                print("Quota/Rate limit hit. Waiting 5s before trying next model...")
                import time
                time.sleep(5) # Increased wait time
            elif "404" in str(e):
                print("Model not found. Trying next model...")
            else:
                # If it's another error (like parsing), we might not want to retry, but let's be safe and try
                print("Unexpected error. Trying next model...")
    
    if not data_json:
        print("All models failed to extract JSON.")
        data_json = {'biller': None, 'amount': None, 'due_date': None}

    # --- HYBRID FALLBACK LOGIC ---
    # If Gemini missed amount or date, try to find them with Regex
    if not data_json.get('amount'):
        print("Gemini missed amount. Trying Regex fallback...")
        reg_amount = extract_amount_regex(email_content)
        if reg_amount:
            print(f"Regex found amount: {reg_amount}")
            data_json['amount'] = f"${reg_amount}" # Format as string
            
    if not data_json.get('due_date'):
        print("Gemini missed date. Trying Regex fallback...")
        reg_date = extract_date_regex(email_content)
        if reg_date:
             print(f"Regex found date: {reg_date}")
             parsed = parse_date_smart(reg_date)
             if parsed:
                 data_json['due_date'] = parsed
             else:
                 # If parsing fails, just keep the raw regex string, it's better than nothing
                 data_json['due_date'] = reg_date

    return data_json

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
    
    # 1. Start Notification
    send_telegram(f"🔍 *Rybot Started*\nscanning your emails for bills...")

    emails = fetch_emails()
    print(f"Found {len(emails)} potential bill emails.")

    today = datetime.date.today()
    bills_found = []

    for email_item in emails:
        email_subject = email_item['subject']
        email_body = email_item['body']
        sender = email_item.get('sender', 'Unknown Sender')
        
        print(f"\nDEBUG: Analyzing Email: '{email_subject}'")
        
        data = analyze_with_gemini(email_body)
        if data:
            print(f"Extracted data: {data}")
            due_date_str = data.get('due_date')
            amount = data.get('amount')
            
            # Smart Biller Name Logic:
            # If AI extracted a name, use it. If "Unknown" or null, use Sender Name.
            biller = data.get('biller')
            if not biller or biller == "Unknown Biller":
                # Clean up sender name (often "Name <email@domain.com>")
                if "<" in sender:
                    biller = sender.split("<")[0].strip().replace('"', '')
                else:
                    biller = sender
            
            if not biller:
                biller = "Unknown Vendor"

            # RELAXED FILTER: Include bill even if fields are missing (N/A)
            # We trust the search query + subject keywords enough to report it
            
            formatted_date = due_date_str if due_date_str else "N/A"
            formatted_amount = amount if amount else "N/A"
            days_diff = None
            
            if due_date_str:
                try:
                    due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
                    days_diff = (due_date - today).days
                except ValueError:
                    print(f"Could not parse date: {due_date_str}")
                    formatted_date = f"{due_date_str} (Unparsed)"

            # Filter: Only add if upcoming (>= 0 days) or unknown date
            # User requested to exclude past due bills as they are likely paid
            if days_diff is None or days_diff >= 0:
                bills_found.append({
                    'biller': biller,
                    'amount': formatted_amount,
                    'due_date': formatted_date,
                    'days_diff': days_diff
                })
            else:
                print(f"Skipping past due bill from {biller} (Due: {formatted_date})")

        else:
            print("Failed to analyze email.")

    # 2. Final Summary Notification
    if bills_found:
        summary_lines = []
        for bill in bills_found:
            # Status icon based on due date
            days = bill['days_diff']
            if days is None:
                icon = "⚪ Date Unknown"
            elif days <= 3:
                icon = "🟠 Due Soon"
            else:
                icon = "🟢 Upcoming"
                
            # Ensure Biller Name is prominent
            summary_lines.append(
                f"• *{bill['biller']}*: {bill['amount']} (Due: {bill['due_date']} | {icon})"
            )
        
        summary_msg = (
            f"✅ *Scan Complete*\n"
            f"Found {len(bills_found)} Upcoming Bills:\n\n" + 
            "\n".join(summary_lines)
        )
        send_telegram(summary_msg)
    else:
        send_telegram("✅ *Scan Complete*\nNo upcoming bills found.")

if __name__ == "__main__":
    main()
