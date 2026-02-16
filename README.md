# Rybot

An autonomous Python-based "Bill Payment Reminder Agent" that scans your Gmail for upcoming bills and sends alerts via Telegram.

## Features

- **Gmail Integration**: Fetches unread emails from the last 24 hours with keywords like "Statement", "Invoice", or "Due".
- **AI Analysis**: Uses Gemini Flash to extract Biller, Amount, and Due Date.
- **Smart Trigger**: Alerts only if the Due Date is exactly 3 days away.
- **Telegram Alerts**: Sends formatted notifications.
- **Automation**: Designed to run daily via GitHub Actions.
- **Web Interface**: Includes a Flask-based web interface for easy testing and execution.

## Setup

### Prerequisites

- Python 3.11+
- A Google Cloud Project with Gmail API enabled.
- A Telegram Bot.
- A Gemini API Key.

### Environment Variables

Create a `.env` file in the root directory for local development, or set these as Secrets in your GitHub repository.

```env
# Google Gmail API Credentials
# You can download the credentials.json from Google Cloud Console
# and point to it, or paste the content here (for GitHub Actions logic)
GMAIL_CREDENTIALS_JSON='{"installed":{"client_id":"...","project_id":"...","auth_uri":"...","token_uri":"...","auth_provider_x509_cert_url":"...","client_secret":"...","redirect_uris":["..."]}}'

# Or if using a token.json for already authenticated session (recommended for headless)
GMAIL_TOKEN_JSON='{"token": "...", "refresh_token": "...", "token_uri": "https://oauth2.googleapis.com/token", "client_id": "...", "client_secret": "...", "scopes": ["https://www.googleapis.com/auth/gmail.readonly"], "universe_domain": "googleapis.com", "account": "", "expiry": "..."}'

# Telegram Configuration
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
TELEGRAM_CHAT_ID=your_telegram_chat_id

# Gemini API Key
GEMINI_API_KEY=your_gemini_api_key
```

### Installation

1.  Clone the repository.
2.  Install dependencies:
    ```bash
    pip install -r requirements.txt
    ```

### Usage

**Option 1: Command Line**

Run the script manually:

```bash
python main.py
```

**Option 2: Web Interface (For Testing)**

Start the web interface:

```bash
python app.py
```
Open the provided URL (default: `http://localhost:3000`) in your browser. Paste your credentials into the form and click "Run Agent Now" to execute the script.

### Testing

To validate the "3-day lead time" logic, run the included test suite:

```bash
python -m unittest tests/test_agent.py
```

### Automation

The project includes a GitHub Action workflow `.github/workflows/daily_check.yml` that runs the script daily at 09:00 UTC. Ensure you add the environment variables as Secrets in your GitHub repository settings.

## Logic

1.  **Fetch**: Searches specifically for unread emails received in the last 24 hours containing "Statement", "Invoice", or "Due".
2.  **Analyze**: Passes the email body to Gemini to extract structured data (Biller, Amount, Due Date).
3.  **Filter**: Checks if the Due Date is exactly 3 days from the current date.
4.  **Notify**: If the condition is met, sends a Telegram message.
