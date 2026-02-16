import os
import json
from google_auth_oauthlib.flow import InstalledAppFlow
from google.oauth2.credentials import Credentials

# Scopes required for the application
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

def get_token():
    """
    Generates a token.json file from credentials.json using the InstalledAppFlow.
    """
    if not os.path.exists('credentials.json'):
        print("❌ Error: 'credentials.json' not found.")
        print("   Please download your OAuth 2.0 Client IDs JSON file from Google Cloud Console.")
        print("   Save it as 'credentials.json' in this directory.")
        return

    print("🚀 Starting OAuth flow...")
    try:
        flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
        creds = flow.run_local_server(port=0)
        
        token_data = json.loads(creds.to_json())
        
        print("\n✅ Authentication successful!")
        print("📝 Your Token JSON is below. Copy the ENTIRE content between the lines:")
        print("-" * 20)
        print(json.dumps(token_data))
        print("-" * 20)
        
        # Also save to file
        with open('token.json', 'w') as token_file:
            token_file.write(creds.to_json())
        print("💾 Also saved to 'token.json' in this directory.")
        
    except Exception as e:
        print(f"\n❌ An error occurred: {e}")

if __name__ == '__main__':
    get_token()
