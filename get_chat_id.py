import os
import json
import time
import urllib.request
import urllib.error

def get_chat_id():
    # Try to get token from env, otherwise ask user
    bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
    
    print("\n--- Telegram Chat ID Finder ---")
    if not bot_token:
        print("Telegram Bot Token not found in environment.")
        bot_token = input("Please paste your Telegram Bot Token here: ").strip()
    
    if not bot_token:
        print("Error: No token provided. Exiting.")
        return

    print(f"\nUsing Bot Token: {bot_token[:5]}... (hidden)")
    print("1. Please send a message (e.g., 'Hello') to your bot in Telegram.")
    print("2. Waiting for message...")

    url = f"https://api.telegram.org/bot{bot_token}/getUpdates"
    
    # Poll for a few seconds to get updates
    for i in range(10):
        try:
            with urllib.request.urlopen(url) as response:
                data = json.loads(response.read().decode())
                
                if data.get('ok'):
                    results = data.get('result', [])
                    if results:
                        # Get the most recent message
                        latest = results[-1]
                        chat = latest.get('message', {}).get('chat', {})
                        chat_id = chat.get('id')
                        username = chat.get('username')
                        first_name = chat.get('first_name')
                        
                        if chat_id:
                            print("\n✅ SUCCESS! Found Chat ID:")
                            print(f"--------------------------------------------------")
                            print(f"Chat ID: {chat_id}")
                            print(f"User: {first_name} (@{username})")
                            print(f"--------------------------------------------------")
                            print("Copy this Chat ID and paste it into the application settings.")
                            return
                else:
                    print(f"Error from Telegram API: {data}")
                
        except urllib.error.URLError as e:
            print(f"Network error: {e}")
        except Exception as e:
            print(f"Error checking for updates: {e}")
            
        time.sleep(2)
        print(".", end="", flush=True)

    print("\n\n❌ No messages found yet. Make sure you have messaged your bot recently.")

if __name__ == "__main__":
    get_chat_id()
