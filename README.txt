Bhojpuri Voice AI Assistant

A voice-first assistant for rural users: listens in Bhojpuri/Hindi, replies in a friendly rural tone.
Offline STT: Vosk. Offline TTS: pyttsx3. LLM: OpenAI (if OPENAI_API_KEY), or Ollama local model, else rule-based fallback.

Install:
1) python -m venv .venv
2) Activate venv (Windows: .venv\Scripts\activate, Linux/macOS: source .venv/bin/activate)
3) pip install -U pip
4) pip install -r requirements.txt

Vosk Hindi model:
- Download "vosk-model-small-hi-0.22" from https://alphacephei.com/vosk/models
- Unzip to ./models/vosk-model-small-hi-0.22
- Or set env: VOSK_MODEL_PATH=/full/path/to/vosk-model-small-hi-0.22

Run with OpenAI:
- Set OPENAI_API_KEY in env
- python assistant.py

Run with Ollama (local):
- Install Ollama, pull a model: ollama pull llama3.1:8b-instruct
- (optional) set OLLAMA_MODEL
- python assistant.py

Use:
- Press ENTER -> speak up to ~8 sec
- Say "band karo" to exit
