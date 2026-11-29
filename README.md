# KisanSaathi+ — Run Instructions

## Quick Start (Windows)

```bash
cd kisansaathi
run.bat
```

## Manual Steps

```bash
# 1. Create virtual environment
cd backend
python -m venv venv
venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set API keys (copy .env.example → .env and fill in)
copy ..\.env.example .env

# 4. Run server
uvicorn main:app --host 0.0.0.0 --port 8000 --reload

# 5. Open browser
# http://localhost:8000
```

## API Keys Needed

| Key | Where to get | Cost |
|-----|-------------|------|
| `BHASHINI_USER_ID` + `BHASHINI_ULCA_KEY` + `BHASHINI_INFERENCE_KEY` | [bhashini.gov.in](https://bhashini.gov.in) → Register → Developer | **Free** |
| `GEMINI_API_KEY` | [aistudio.google.com](https://aistudio.google.com) | **Free tier** |

> Without API keys, the app falls back to: browser Web Speech API (STT), rule-based extraction, and browser TTS. Demo mode works fully offline.

## Demo Mode (No mic needed)

Click any of the **Demo Mode** buttons on the home screen:
- **Hindi – Equipment**: Tractor + Rotavator request
- **Hindi – Labour**: 4 workers for paddy harvest
- **Marathi – Equipment**: Tractor request
- **Bengali – Labour**: 4 workers for harvest

## Voice Flow

```
1. Press big mic button → speak in any Indian language
2. App confirms what it understood → say "हाँ" or tap ✔
3. App searches nearby owners (10 km radius)
4. Owner's offer read aloud → accept / negotiate / reject
5. Booking confirmed → voice reminders set
6. After work: say "काम पूरा हो गया" → rate & record payment
```

## Role Switching

Top-right **Role** button switches between:
- 👨‍🌾 **Farmer** — requests equipment/labour
- 🔧 **Owner** — sees incoming requests, submits offers

## Dev Panel

Click **🔧 Dev Panel** at bottom to see:
- Detected language
- Live transcript + confidence score
- Extracted JSON from LLM
- Metrics: time-to-booking, chars typed (always 0!), voice retries

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `POST /api/stt` | Speech-to-text via Bhashini |
| `POST /api/tts` | Text-to-speech via Bhashini |
| `POST /api/extract` | LLM intent extraction |
| `POST /api/request/create` | Create booking request + match |
| `POST /api/offer/submit` | Owner submits offer |
| `POST /api/offer/respond` | Farmer accepts/rejects/counters |
| `POST /api/booking/complete` | Mark work done + rating |
| `GET /api/demo/phrases` | List demo phrases |
| `POST /api/demo/run/{id}` | Run a demo phrase |
| `GET /api/metrics` | Booking metrics |
| `GET /api/debug/transcript_log` | Full transcript log |

## Languages Supported

Hindi, Marathi, Bengali, Tamil, Telugu, Kannada, Malayalam, Gujarati, Punjabi, Odia, Assamese, Urdu, English
(+ regional accents, Hinglish, code-mixing)

