import os
from dotenv import load_dotenv
from google import genai

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

key = os.getenv("GEMINI_API_KEY")
if not key:
    raise SystemExit("No GEMINI_API_KEY found in .env")

client = genai.Client(api_key=key)

# First, list the models your key can actually use, so we pick a real one.
print("Available models:")
for m in client.models.list():
    if "generateContent" in getattr(m, "supported_actions", []) or True:
        print("  ", m.name)