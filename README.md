# CulturaMind

A chat app for days when you're not feeling great. You tell it how you feel, it replies using Google's Gemini model, and it suggests a Spotify playlist to go with the mood. I built it for a hackathon with Flask and plain JavaScript.

It isn't a medical service and can't replace a counsellor. If a message mentions suicide or self-harm, the app skips the AI and the playlist and shows a helpline number instead. That check is a simple word match, so it will miss things.

## How it works

1. The browser sends your message to a Flask endpoint, `/api/chat`.
2. The server adds it to your conversation and sends the whole conversation to Gemini, so it remembers what you said earlier.
3. It searches Spotify for a playlist that matches your message.
4. The reply and playlist show up in the chat, and the browser reads the reply aloud.

You can also talk instead of typing, in browsers that support speech recognition.

Conversations stay in the server's memory. They're never saved to disk, and they're gone when the server restarts.

## Run it

You need Python 3.10 or newer, a [Gemini API key](https://aistudio.google.com/), and a client ID and secret from the [Spotify developer dashboard](https://developer.spotify.com/dashboard). Without the Spotify keys the chat still works, just with no playlists.

```bash
git clone https://github.com/Faiz786-nuke/CulturaMind.git
cd CulturaMind
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then add your keys
python app.py
```

Open http://localhost:5000. On a Mac, AirPlay often uses that port, so run `PORT=5050 python app.py` instead.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use fake API replies, so they don't need any keys.

## Known problems

- The Qloo recommendations don't work yet. The code reads the response in the wrong format, so nothing comes back.
- It only works with one server process, because conversations are kept in memory.
