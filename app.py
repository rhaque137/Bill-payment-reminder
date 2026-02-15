import os
import sys
import io
import datetime
import contextlib
import importlib
from flask import Flask, request, render_template_string

# We assume 'main.py' is in the same directory and contains the logic
import main

app = Flask(__name__)

TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Rybot Test Interface</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; max-width: 800px; margin: 0 auto; padding: 2rem; line-height: 1.5; color: #333; }
        h1 { margin-bottom: 1rem; }
        .card { background: #fff; border: 1px solid #ddd; border-radius: 8px; padding: 1.5rem; margin-bottom: 1.5rem; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
        .form-group { margin-bottom: 1rem; }
        label { display: block; font-weight: 600; margin-bottom: 0.5rem; }
        input[type="text"], input[type="password"], textarea { width: 100%; padding: 0.5rem; border: 1px solid #ccc; border-radius: 4px; box-sizing: border-box; font-family: monospace; }
        textarea { height: 120px; resize: vertical; }
        button { background-color: #0070f3; color: white; border: none; padding: 0.75rem 1.5rem; border-radius: 4px; font-size: 1rem; cursor: pointer; transition: background-color 0.2s; }
        button:hover { background-color: #0051a2; }
        pre { background: #f4f4f4; padding: 1rem; border-radius: 4px; overflow-x: auto; border: 1px solid #eee; }
        .instructions { background-color: #f0f7ff; border-left: 4px solid #0070f3; padding: 1rem; margin-bottom: 1.5rem; }
    </style>
</head>
<body>
    <h1>🤖 Rybot Test Runner</h1>

    <div class="instructions">
        <p><strong>Instructions:</strong> Use this interface to test Rybot immediately. Paste your API credentials below. These are used only for this session execution.</p>
    </div>

    <div class="card">
        <form method="POST" action="/run">
            <div class="form-group">
                <label for="gmail_token">GMAIL_TOKEN_JSON</label>
                <div style="font-size: 0.85rem; color: #666; margin-bottom: 0.5rem;">Paste the full JSON content from your token file.</div>
                <textarea name="gmail_token" id="gmail_token" placeholder='{"token": "...", "refresh_token": "...", ...}' required>{{ gmail_token }}</textarea>
            </div>

            <div class="form-group">
                <label for="gemini_api_key">GEMINI_API_KEY</label>
                <input type="password" name="gemini_api_key" id="gemini_api_key" value="{{ gemini_api_key }}" required>
            </div>

            <div class="form-group">
                <label for="telegram_bot_token">TELEGRAM_BOT_TOKEN</label>
                <input type="text" name="telegram_bot_token" id="telegram_bot_token" value="{{ telegram_bot_token }}" required>
            </div>

            <div class="form-group">
                <label for="telegram_chat_id">TELEGRAM_CHAT_ID</label>
                <input type="text" name="telegram_chat_id" id="telegram_chat_id" value="{{ telegram_chat_id }}" required>
            </div>

            <div class="form-group">
                <label for="test_mode">
                    <input type="checkbox" name="test_mode" id="test_mode" value="true">
                    Test Mode (Ignore 3-day Due Date Rule)
                </label>
                <div style="font-size: 0.85rem; color: #666;">If checked, Rybot will send a notification for ANY bill found, regardless of the due date.</div>
            </div>

            <button type="submit">Run Agent Now</button>
        </form>
    </div>

    {% if logs %}
    <div class="card">
        <h2>Execution Logs</h2>
        <pre>{{ logs }}</pre>
    </div>
    {% endif %}
</body>
</html>
"""

@app.route('/', methods=['GET'])
def index():
    return render_template_string(TEMPLATE, logs="", gmail_token="", gemini_api_key="", telegram_bot_token="", telegram_chat_id="")

@app.route('/run', methods=['POST'])
def run_agent():
    # Extract form data
    gmail_token = request.form.get('gmail_token', '')
    gemini_key = request.form.get('gemini_api_key', '')
    bot_token = request.form.get('telegram_bot_token', '')
    chat_id = request.form.get('telegram_chat_id', '')
    test_mode = request.form.get('test_mode', 'false')

    # Set environment variables
    os.environ['GMAIL_TOKEN_JSON'] = gmail_token
    os.environ['GEMINI_API_KEY'] = gemini_key
    os.environ['TELEGRAM_BOT_TOKEN'] = bot_token
    os.environ['TELEGRAM_CHAT_ID'] = chat_id
    os.environ['RYBOT_TEST_MODE'] = test_mode

    # Capture stdout/stderr
    log_capture = io.StringIO()

    try:
        with contextlib.redirect_stdout(log_capture), contextlib.redirect_stderr(log_capture):
            print(f"--- Starting Rybot Execution at {datetime.datetime.now()} ---")
            # Reload main to ensure it picks up new env vars if it reads them at module level
            # Specifically for genai.configure() which usually happens at top level
            importlib.reload(main)
            main.main()
            print("--- Execution Finished ---")
    except Exception as e:
        log_capture.write(f"\nCRITICAL ERROR: {str(e)}")
        import traceback
        traceback.print_exc(file=log_capture)

    return render_template_string(
        TEMPLATE,
        logs=log_capture.getvalue(),
        gmail_token=gmail_token,
        gemini_api_key=gemini_key,
        telegram_bot_token=bot_token,
        telegram_chat_id=chat_id
    )

if __name__ == '__main__':
    # Bind to 0.0.0.0:3000 for external access in the sandbox
    app.run(host='0.0.0.0', port=3000)
