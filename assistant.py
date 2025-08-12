#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bhojpuri Voice AI Assistant (offline STT + TTS, pluggable LLM)
- STT: Vosk (offline)
- TTS: pyttsx3 (offline)
- LLM: OpenAI (if OPENAI_API_KEY set) OR Ollama (if running) OR simple rule-based fallback

Controls:
1) Press ENTER to start recording (8 sec max). Speak clearly in Bhojpuri/Hindi.
2) Wait for the assistant to reply in voice.
3) Say "band karo" / "exit" to quit.
"""

import os
import sys
import json
import queue
import time
from pathlib import Path

# Audio + STT (offline)
import sounddevice as sd
from vosk import Model, KaldiRecognizer

# TTS (offline)
import pyttsx3

# HTTP for LLM backends
import requests

### ----------------- Config -----------------

# Vosk model path: set via env or put folder in ./models/vosk-model-small-hi-0.22
DEFAULT_VOSK_DIR = Path("models/vosk-model-small-hi-0.22")
VOSK_MODEL_PATH = Path(os.environ.get("VOSK_MODEL_PATH", str(DEFAULT_VOSK_DIR)))

# Audio settings
SAMPLE_RATE = 16000  # Vosk works well at 16k
CHANNELS = 1
RECORD_SECONDS = 8  # per utterance

# LLM preferences
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "").strip()
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.1:8b-instruct")

# System prompt to enforce Bhojpuri tone
SYSTEM_PROMPT = (
    "Tum ek madadgar awaaz-sahayak ho jo Bhojpuri/Hindi me baat karta hai, "
    "gaon ke andaaz me seedhi, chhoti line me jawab deta hai. "
    "Zarurat padne par sadharan udaharan deta hai. "
    "Jargon aur angrezi shabd ghat rakho; zaroori ho tabhi angrezi bolo. "
    "Awaaz me bolne layak chhote, saaf, garamjoshi se bhare jawab do."
)

EXIT_KEYWORDS = {"band karo", "exit", "quit", "bahar niklo", "stop"}

### --------------- Utilities ----------------

def say(text: str):
    """Speak out the text via pyttsx3 TTS."""
    engine = pyttsx3.init()
    # Slightly slower for clarity
    rate = engine.getProperty('rate')
    engine.setProperty('rate', int(rate * 0.9))
    engine.say(text)
    engine.runAndWait()

def normalize_transcript(text: str) -> str:
    return (text or "").strip().lower()

def is_exit_intent(text: str) -> bool:
    t = normalize_transcript(text)
    return any(k in t for k in EXIT_KEYWORDS)

### --------------- STT (Vosk) ---------------

def load_vosk_or_die(model_path: Path) -> Model:
    if not model_path.exists():
        print(f"[!] Vosk model not found at: {model_path}")
        print("    Set VOSK_MODEL_PATH env var OR place model at ./models/vosk-model-small-hi-0.22")
        print("    Download (example): https://alphacephei.com/vosk/models")
        sys.exit(1)
    try:
        return Model(str(model_path))
    except Exception as e:
        print("[!] Failed to load Vosk model:", e)
        sys.exit(1)

def record_and_transcribe(model: Model) -> str:
    """Record fixed seconds and transcribe using Vosk (Hindi)."""
    q = queue.Queue()

    def callback(indata, frames, time_info, status):
        q.put(bytes(indata))

    rec = KaldiRecognizer(model, SAMPLE_RATE)
    rec.SetWords(True)

    print("🎙️  Bolna shuru karo... (max ~8 sec)")
    with sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=8000, dtype='int16',
                           channels=CHANNELS, callback=callback):
        start = time.time()
        while time.time() - start < RECORD_SECONDS:
            data = q.get()
            rec.AcceptWaveform(data)
        # finalize
        result = json.loads(rec.FinalResult())
        text = result.get("text", "").strip()
        return text

### --------------- LLM Backends -------------

def call_openai(messages):
    url = "https://api.openai.com/v1/chat/completions"
    headers = {"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 300,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"].strip()

def call_ollama(messages):
    system = ""
    user = ""
    for m in messages:
        if m["role"] == "system":
            system += m["content"] + "\n"
        elif m["role"] == "user":
            user += m["content"] + "\n"
    prompt = f"<<SYS>>\n{system}\n<</SYS>>\nUser: {user}\nAssistant:"
    url = f"{OLLAMA_URL}/api/generate"
    payload = {"model": OLLAMA_MODEL, "prompt": prompt, "stream": False, "options": {"temperature": 0.7, "num_ctx": 4096}}
    resp = requests.post(url, json=payload, timeout=120)
    resp.raise_for_status()
    data = resp.json()
    return data.get("response", "").strip()

def rule_based_fallback(user_text: str) -> str:
    t = user_text.lower()
    if any(x in t for x in ["gehu", "गेहूं", "गेहु", "wheat"]):
        return "Gehu ke daam lagbhag 2000 se 2300 rupiya quintal chal raha. Apne mandi se confirm kar le bhaiya."
    if any(x in t for x in ["mausam", "weather", "baarish", "rain"]):
        return "Aaj halka badal ba, shaam tak pani gir sakela. Khet ke kaam jaldi nipta da."
    if any(x in t for x in ["yojna", "scheme", "sarkari"]):
        return "PM-Kisan, ration, health card jaisi yojna ba. Block office pe form mil jala."
    if any(x in t for x in ["joke", "majak", "hasi"]):
        return "Ek chhota: Masterji— homework kahan? Bachcha— phone me ba. Phone ke password bhulai gail!"
    return "Theek ba, thoda aur bata, tabhi acchi madad kari."

def generate_reply(user_text: str) -> str:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_text},
    ]
    if OPENAI_API_KEY:
        try:
            return call_openai(messages)
        except Exception as e:
            print("[!] OpenAI error:", e)
    try:
        return call_ollama(messages)
    except Exception as e:
        print("[!] Ollama error:", e)
    return rule_based_fallback(user_text)

### --------------- Main Loop ----------------

def main():
    print("===== Bhojpuri Voice Assistant =====")
    print("ENTER dabao -> bolo (8 sec). 'band karo' bole to band ho jayega.")
    model = load_vosk_or_die(VOSK_MODEL_PATH)

    try:
        say("Namaste! Ka haal ba? Hum taiyar bani.")
    except Exception as e:
        print("[!] TTS init warning:", e)

    while True:
        input('\n👉  Record karne ke liye ENTER dabaiye... ')
        user_text = record_and_transcribe(model)
        print(f"🗣️  Aapne bola: {user_text!r}")

        if not user_text:
            say("Awaj sahi se na aail. Dobara kahiye.")
            continue

        if is_exit_intent(user_text):
            say("Thik ba, phir milab. Namaste!")
            print("👋  Exiting.")
            break

        reply = generate_reply(user_text)
        print(f"🤖  Sahayak: {reply}")
        try:
            say(reply)
        except Exception as e:
            print("[!] TTS error:", e)
            print("Assistant:", reply)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋  Exiting by user.")
