import os
import requests
from src.env import load_env

load_env()

k = os.environ.get("GEMINI_API_KEY", "")
r = requests.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", headers={"x-goog-api-key": k}, timeout=30)
print("GEMINI", r.status_code)
if r.ok:
    for m in r.json().get("models", []):
        if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in m["name"]:
            print("  ", m["name"].replace("models/", ""))

k = os.environ.get("GROQ_API_KEY", "")
r = requests.get("https://api.groq.com/openai/v1/models", headers={"Authorization": "Bearer " + k}, timeout=30)
print("GROQ", r.status_code)
if r.ok:
    for m in sorted(r.json().get("data", []), key=lambda x: x["id"]):
        print("  ", m["id"])
