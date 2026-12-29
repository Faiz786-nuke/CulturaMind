import os
import re
import uuid
import base64
from datetime import datetime

import requests
from dotenv import load_dotenv
from flask import Flask, request, render_template, session, jsonify

load_dotenv()

# === CONFIG ===
# Keys come from the environment (see .env.example). Never commit real ones.
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")
QLOO_API_KEY = os.environ.get("QLOO_API_KEY", "")
SPOTIFY_CLIENT_ID = os.environ.get("SPOTIFY_CLIENT_ID", "")
SPOTIFY_CLIENT_SECRET = os.environ.get("SPOTIFY_CLIENT_SECRET", "")
REQUEST_TIMEOUT = 20

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or os.urandom(24)

# Chats live in memory only: gone on restart, never written to disk.
# This works for one server process. More than one would need a shared store.
HISTORIES = {}

CRISIS_PATTERN = re.compile(
    r"\b(suicid\w*|kill(ing)? myself|end(ing)? my life|want to die|self[- ]?harm\w*|hurt(ing)? myself)\b",
    re.IGNORECASE,
)
CRISIS_REPLY = (
    "I'm really sorry you're feeling this much pain. I'm only an app, and you deserve a real person "
    "with you right now. In India you can call Tele MANAS on 14416, free, any time of day. "
    "If you're in immediate danger, call 112. If there's someone you trust, "
    "please reach out to them now and tell them what you told me."
)

# === Helpers ===
def get_timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def get_history():
    return HISTORIES.setdefault(session["session_id"], [])

def get_gemini_response(history):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    headers = {"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY}
    system_prompt = {
        "role": "user",
        "parts": [{"text": "You are CulturaMind, a compassionate mental wellness assistant. Be empathetic and uplifting. Suggest music, movies, or activities that align with emotional well-being."}]
    }
    user_messages = [
        {"role": "user", "parts": [{"text": msg["content"]}]} if msg["role"] == "user"
        else {"role": "model", "parts": [{"text": msg["content"]}]}
        for msg in history
    ]
    body = {"contents": [system_prompt] + user_messages}
    
    try:
        r = requests.post(url, headers=headers, json=body, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
        return r.json()['candidates'][0]['content']['parts'][0]['text']
    except Exception as e:
        app.logger.error(f"Gemini API Error: {str(e)}")
        return "I'm having trouble processing that. Could you try again?"

def get_qloo_tastes(query):
    if not QLOO_API_KEY:
        return []
    url = "https://hackathon.api.qloo.com"
    params = {"q": query, "type": "music,movie,show", "info": 1, "limit": 3, "k": QLOO_API_KEY}
    try:
        r = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
        results = r.json().get("Similar", {}).get("Results", [])
        return [item["Name"] for item in results] if results else []
    except Exception as e:
        app.logger.error(f"Qloo API Error: {str(e)}")
        return []

def get_spotify_token():
    if not (SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET):
        return None
    auth_str = f"{SPOTIFY_CLIENT_ID}:{SPOTIFY_CLIENT_SECRET}"
    b64_auth_str = base64.b64encode(auth_str.encode()).decode()
    headers = {
        "Authorization": f"Basic {b64_auth_str}",
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {"grant_type": "client_credentials"}
    try:
        r = requests.post("https://accounts.spotify.com/api/token", headers=headers, data=data, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
        return r.json()["access_token"]
    except Exception as e:
        app.logger.error(f"Spotify Token Error: {str(e)}")
        return None

def get_spotify_playlist(mood):
    token = get_spotify_token()
    if not token:
        return None
    
    headers = {"Authorization": f"Bearer {token}"}
    params = {"q": f"{mood} playlist", "type": "playlist", "limit": 1}
    try:
        r = requests.get("https://api.spotify.com/v1/search", headers=headers, params=params, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
        items = r.json().get("playlists", {}).get("items", [])
        if items:
            return {
                "name": items[0]["name"],
                "url": items[0]["external_urls"]["spotify"],
                "image": items[0]["images"][0]["url"] if items[0]["images"] else None
            }
    except Exception as e:
        app.logger.error(f"Spotify Playlist Error: {str(e)}")
    return None

# === Routes ===
@app.before_request
def initialize_session():
    if "session_id" not in session:
        session["session_id"] = str(uuid.uuid4())

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    user_msg = str(data.get("message", "")).strip()
    
    if not user_msg:
        return jsonify({"error": "Empty message"}), 400

    # Store user message
    history = get_history()
    history.append({
        "role": "user",
        "content": user_msg,
        "timestamp": get_timestamp()
    })

    # Someone in danger gets a helpline, not a playlist
    if CRISIS_PATTERN.search(user_msg):
        history.append({
            "role": "assistant",
            "content": CRISIS_REPLY,
            "timestamp": get_timestamp(),
            "playlist": None
        })
        return jsonify({"response": CRISIS_REPLY, "playlist": None})

    # Generate response
    try:
        # Get recommendations
        qloo_results = get_qloo_tastes(user_msg)
        ai_response = get_gemini_response(history)
        playlist = get_spotify_playlist(user_msg)
        
        # Format full response
        full_response = ai_response
        if qloo_results:
            full_response += f"\n\n🎭 You might enjoy: {', '.join(qloo_results)}"

        # Store assistant response
        history.append({
            "role": "assistant",
            "content": full_response,
            "timestamp": get_timestamp(),
            "playlist": playlist
        })

        return jsonify({
            "response": full_response,
            "playlist": playlist
        })

    except Exception as e:
        app.logger.error(f"Chat Error: {str(e)}")
        return jsonify({"error": "Something went wrong. Please try again."}), 500

@app.route("/api/history")
def history_route():
    return jsonify(get_history())

@app.route("/api/clear", methods=["POST"])
def clear_history():
    HISTORIES.pop(session["session_id"], None)
    return jsonify({"status": "cleared"})

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=int(os.environ.get("PORT", 5000)))
