"""
KisanSaathi+ — FastAPI backend
Handles: STT (Bhashini / Web Speech fallback), LLM extraction,
matching engine, booking lifecycle, TTS, demo mode.
"""

import os, json, base64, uuid, math, time, re
from datetime import datetime, date, timedelta
from typing import Optional, List
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from pydantic import BaseModel
import httpx
import sqlite3

# ── Env / config ───────────────────────────────────────────────────────────────
BHASHINI_USER_ID      = os.getenv("BHASHINI_USER_ID", "")
BHASHINI_ULCA_KEY     = os.getenv("BHASHINI_ULCA_KEY", "")
BHASHINI_INFERENCE_KEY= os.getenv("BHASHINI_INFERENCE_KEY", "")
GEMINI_API_KEY        = os.getenv("GEMINI_API_KEY", "")

BHASHINI_CONFIG_URL   = "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"
BHASHINI_COMPUTE_URL  = "https://dhruva-api.bhashini.gov.in/services/inference/pipeline"
BHASHINI_PIPELINE_ID  = "64392f96daac500b55c543cd"

DB_PATH = os.path.join(os.path.dirname(__file__), "kisansaathi.db")

# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(title="KisanSaathi+", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")
app.mount("/static", StaticFiles(directory=os.path.join(FRONTEND_DIR, "static")), name="static")

# ── Database ───────────────────────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        name TEXT,
        role TEXT,  -- farmer | owner | labour_lead
        language TEXT DEFAULT 'hi',
        village TEXT,
        lat REAL,
        lon REAL,
        phone TEXT
    );

    CREATE TABLE IF NOT EXISTS equipment (
        id TEXT PRIMARY KEY,
        owner_id TEXT,
        type TEXT,  -- tractor | rotavator | sprayer | thresher
        daily_rate REAL,
        available INTEGER DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS labour_groups (
        id TEXT PRIMARY KEY,
        lead_id TEXT,
        size INTEGER,
        daily_rate REAL,
        tasks TEXT,  -- comma-separated: harvesting,sowing,spraying
        available INTEGER DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS requests (
        id TEXT PRIMARY KEY,
        farmer_id TEXT,
        req_type TEXT,  -- equipment | labour
        equipment_types TEXT,  -- JSON list
        labour_count INTEGER,
        task TEXT,
        crop TEXT,
        date TEXT,
        time_slot TEXT,
        area_value REAL,
        area_unit TEXT DEFAULT 'bigha',
        duration INTEGER DEFAULT 1,
        location TEXT,
        lat REAL,
        lon REAL,
        status TEXT DEFAULT 'open',  -- open | matched | confirmed | completed | cancelled
        created_at TEXT,
        completed_at TEXT,
        payment_amount REAL,
        rating INTEGER
    );

    CREATE TABLE IF NOT EXISTS offers (
        id TEXT PRIMARY KEY,
        request_id TEXT,
        responder_id TEXT,
        responder_type TEXT,  -- owner | labour_lead
        proposed_time TEXT,
        rate REAL,
        rate_unit TEXT DEFAULT 'bigha',
        total_amount REAL,
        status TEXT DEFAULT 'pending',  -- pending | accepted | rejected | counter
        round INTEGER DEFAULT 1,
        transcript TEXT,
        created_at TEXT
    );

    CREATE TABLE IF NOT EXISTS bookings (
        id TEXT PRIMARY KEY,
        request_id TEXT,
        offer_id TEXT,
        farmer_id TEXT,
        responder_id TEXT,
        confirmed_at TEXT,
        reminder_sent INTEGER DEFAULT 0,
        status TEXT DEFAULT 'confirmed',  -- confirmed | completed | disputed
        payment_amount REAL,
        rating INTEGER,
        rating_comment TEXT
    );

    CREATE TABLE IF NOT EXISTS transcript_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT,
        step TEXT,
        raw_input TEXT,
        detected_lang TEXT,
        confidence REAL,
        transcript TEXT,
        extracted_json TEXT,
        tts_text TEXT,
        created_at TEXT
    );
    """)
    conn.commit()
    _seed_mock_data(conn)
    conn.close()

def _seed_mock_data(conn):
    c = conn.cursor()
    if c.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
        return  # already seeded

    villages = [
        ("v1", "Rampur",    27.18, 82.95),
        ("v2", "Sitapur",   27.56, 80.68),
        ("v3", "Dhanaura",  28.92, 78.26),
        ("v4", "Kolhapur",  16.70, 74.24),
    ]

    users = [
        ("farmer_01","Suresh Kumar",  "farmer",      "hi", "Rampur",   27.18, 82.95, "9876543210"),
        ("farmer_02","Priya Devi",    "farmer",      "hi", "Sitapur",  27.57, 80.70, "9876543211"),
        ("farmer_03","Rajan Patil",   "farmer",      "mr", "Kolhapur", 16.71, 74.25, "9876543212"),
        ("farmer_04","Meena Kumari",  "farmer",      "bn", "Dhanaura", 28.93, 78.27, "9876543213"),
        # owners
        ("owner_01", "Ramesh Yadav",  "owner",       "hi", "Rampur",   27.19, 82.96, "9876540001"),
        ("owner_02", "Dinesh Singh",  "owner",       "hi", "Rampur",   27.17, 82.94, "9876540002"),
        ("owner_03", "Santosh Gupta", "owner",       "hi", "Sitapur",  27.56, 80.69, "9876540003"),
        ("owner_04", "Vijay Jadhav",  "owner",       "mr", "Kolhapur", 16.70, 74.26, "9876540004"),
        ("owner_05", "Anil Sharma",   "owner",       "hi", "Dhanaura", 28.92, 78.28, "9876540005"),
        ("owner_06", "Sunil Verma",   "owner",       "hi", "Rampur",   27.20, 82.97, "9876540006"),
        # labour leads
        ("lead_01",  "Bhola Prasad",  "labour_lead", "hi", "Rampur",   27.18, 82.96, "9876541001"),
        ("lead_02",  "Kalu Ram",      "labour_lead", "hi", "Sitapur",  27.57, 80.68, "9876541002"),
        ("lead_03",  "Ganesh Patil",  "labour_lead", "mr", "Kolhapur", 16.70, 74.24, "9876541003"),
        ("lead_04",  "Ravi Das",      "labour_lead", "hi", "Dhanaura", 28.93, 78.26, "9876541004"),
        ("lead_05",  "Hari Lal",      "labour_lead", "hi", "Rampur",   27.19, 82.95, "9876541005"),
    ]
    c.executemany("INSERT INTO users VALUES (?,?,?,?,?,?,?,?)", users)

    equipment_rows = [
        ("eq_01","owner_01","tractor",  1200.0, 1),
        ("eq_02","owner_01","rotavator", 800.0, 1),
        ("eq_03","owner_02","tractor",  1100.0, 1),
        ("eq_04","owner_03","rotavator", 750.0, 1),
        ("eq_05","owner_03","sprayer",   500.0, 1),
        ("eq_06","owner_04","thresher",  900.0, 1),
        ("eq_07","owner_05","tractor",  1300.0, 1),
        ("eq_08","owner_06","rotavator", 850.0, 1),
        ("eq_09","owner_06","tractor",  1150.0, 1),
        ("eq_10","owner_02","sprayer",   550.0, 1),
    ]
    c.executemany("INSERT INTO equipment VALUES (?,?,?,?,?)", equipment_rows)

    labour_rows = [
        ("lg_01","lead_01", 6, 400.0, "harvesting,sowing",    1),
        ("lg_02","lead_02", 8, 450.0, "harvesting,spraying",  1),
        ("lg_03","lead_03", 5, 420.0, "harvesting,sowing",    1),
        ("lg_04","lead_04", 4, 380.0, "sowing,irrigation",    1),
        ("lg_05","lead_05", 7, 430.0, "harvesting,threshing", 1),
        ("lg_06","lead_02", 3, 400.0, "harvesting,sowing",    1),
        ("lg_07","lead_01", 5, 410.0, "sowing,spraying",      1),
        ("lg_08","lead_04", 6, 390.0, "harvesting,sowing",    1),
    ]
    c.executemany("INSERT INTO labour_groups VALUES (?,?,?,?,?,?)", labour_rows)
    conn.commit()

init_db()

# ── Synonym / dialect table ────────────────────────────────────────────────────
SYNONYMS = {
    # equipment and phonetic/accent misrecognitions
    "prayer": "sprayer", "player": "sprayer", "pray": "sprayer", "spray": "sprayer", "sprey": "sprayer", "spryer": "sprayer", "spray machine": "sprayer", "pump": "sprayer",
    "jotne wala": "rotavator", "hal wala": "rotavator", "hal": "rotavator", "rotavater": "rotavator", "rotavetor": "rotavator", "roter": "rotavator", "rotate": "rotavator",
    "gaadi": "tractor", "traktor": "tractor", "traitor": "tractor", "traiter": "tractor", "trator": "tractor", "trector": "tractor",
    "threshing machine": "thresher", "aanaaj machine": "thresher", "tresher": "thresher", "trasher": "thresher",
    # units & accents
    "bigger": "bigha", "bega": "bigha", "bighaa": "bigha", "beega": "bigha",
    "gaadi": "tractor", "traktor": "tractor",
    "spray machine": "sprayer", "pump": "sprayer",
    "threshing machine": "thresher", "aanaaj machine": "thresher",
    # tasks
    "harvesting": "harvesting", "harvest": "harvesting", "katai": "harvesting", "kataai": "harvesting", "kapni": "harvesting",
    "fasal katna": "harvesting", "dhan katai": "harvesting", "gehun katai": "harvesting",
    "sowing": "sowing", "sow": "sowing", "bunai": "sowing", "beej dalna": "sowing", "buwai": "sowing",
    "irrigation": "irrigation", "seenchar": "irrigation", "sinchaayi": "irrigation", "paani": "irrigation",
    "spraying": "spraying", "spray": "spraying", "chhidkav": "spraying",
    # time
    "kal": "tomorrow", "parson": "day_after_tomorrow",
    "aaj": "today",
    # workers
    "mazdoor": "workers", "log": "workers", "aadmi": "workers",
    "kaamgar": "workers",
}

IMPLAUSIBLE = {"rate_per_bigha_max": 5000, "area_max_bigha": 100}

# ── Bhashini helpers ───────────────────────────────────────────────────────────
async def bhashini_get_service_ids(lang: str, tasks: list[str]) -> dict:
    """Fetch Bhashini serviceIds for given tasks and language."""
    headers = {
        "userID": BHASHINI_USER_ID,
        "ulcaApiKey": BHASHINI_ULCA_KEY,
        "Content-Type": "application/json",
    }
    payload = {
        "pipelineTasks": [{"taskType": t, "config": {"language": {"sourceLanguage": lang}}} for t in tasks],
        "pipelineRequestConfig": {"pipelineId": BHASHINI_PIPELINE_ID},
    }
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(BHASHINI_CONFIG_URL, json=payload, headers=headers)
        r.raise_for_status()
        data = r.json()
    service_map = {}
    for cfg in data.get("pipelineResponseConfig", []):
        task_type = cfg["taskType"]
        service_map[task_type] = cfg["config"][0]["serviceId"]
    return service_map

async def bhashini_asr(audio_b64: str, lang: str) -> dict:
    """STT via Bhashini. Returns {transcript, confidence, language}."""
    try:
        service_ids = await bhashini_get_service_ids(lang, ["asr"])
        payload = {
            "pipelineTasks": [{
                "taskType": "asr",
                "config": {
                    "language": {"sourceLanguage": lang},
                    "serviceId": service_ids["asr"],
                    "audioFormat": "wav",
                    "samplingRate": 16000,
                },
            }],
            "inputData": {"audio": [{"audioContent": audio_b64}]},
        }
        headers = {"Authorization": BHASHINI_INFERENCE_KEY, "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(BHASHINI_COMPUTE_URL, json=payload, headers=headers)
            r.raise_for_status()
            data = r.json()
        output = data["pipelineResponse"][0]["output"][0]
        return {
            "transcript": output.get("source", ""),
            "confidence": output.get("confidence", 0.8),
            "language": lang,
        }
    except Exception as e:
        return {"transcript": "", "confidence": 0.0, "language": lang, "error": str(e)}

async def bhashini_tts(text: str, lang: str, gender: str = "female") -> Optional[str]:
    """TTS via Bhashini. Returns base64-encoded WAV or None."""
    try:
        service_ids = await bhashini_get_service_ids(lang, ["tts"])
        payload = {
            "pipelineTasks": [{
                "taskType": "tts",
                "config": {
                    "language": {"sourceLanguage": lang},
                    "serviceId": service_ids["tts"],
                    "gender": gender,
                    "samplingRate": 8000,
                    "audioFormat": "wav",
                },
            }],
            "inputData": {"input": [{"source": text}]},
        }
        headers = {"Authorization": BHASHINI_INFERENCE_KEY, "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(BHASHINI_COMPUTE_URL, json=payload, headers=headers)
            r.raise_for_status()
            data = r.json()
        audio_content = data["pipelineResponse"][0]["audio"][0]["audioContent"]
        return audio_content
    except Exception as e:
        return None

async def bhashini_translate(text: str, src_lang: str, tgt_lang: str) -> str:
    """Translate text between Indian languages via Bhashini."""
    try:
        service_ids = await bhashini_get_service_ids(src_lang, ["translation"])
        payload = {
            "pipelineTasks": [{
                "taskType": "translation",
                "config": {
                    "language": {"sourceLanguage": src_lang, "targetLanguage": tgt_lang},
                    "serviceId": service_ids.get("translation", ""),
                },
            }],
            "inputData": {"input": [{"source": text}]},
        }
        headers = {"Authorization": BHASHINI_INFERENCE_KEY, "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(BHASHINI_COMPUTE_URL, json=payload, headers=headers)
            r.raise_for_status()
            data = r.json()
        return data["pipelineResponse"][0]["output"][0]["target"]
    except Exception:
        return text  # fallback: return original

# ── LLM extraction ─────────────────────────────────────────────────────────────
EXTRACT_SYSTEM = """You are an agricultural assistant for rural India.
Extract structured information from a farmer's voice transcript (Hindi, Hinglish, or any Indian language).
Return ONLY valid JSON with these fields:
{
  "req_type": "equipment" | "labour",
  "equipment_types": ["tractor","rotavator","sprayer","thresher"],  // list, empty if labour
  "labour_count": null | integer,
  "task": null | "harvesting" | "sowing" | "irrigation" | "spraying" | "threshing",
  "crop": null | string,
  "date": "YYYY-MM-DD" | "today" | "tomorrow" | "day_after_tomorrow",
  "time_slot": "morning" | "afternoon" | "evening" | null,
  "area_value": null | number,
  "area_unit": "bigha" | "acre" | "hectare",
  "duration": 1,
  "location": null | string,
  "language": "hi" | "mr" | "bn" | "ta" | "te" | "kn" | "ml" | "gu" | "pa" | "or" | "as" | "ur" | "en"
}
Today is {today}.
If a field is not mentioned, set it to null.
Synonyms: jotne wala/hal wala = rotavator, gaadi = tractor, katai/kapni = harvesting, buwai/bunai = sowing, mazdoor/log = workers.
Never include explanations. Only JSON."""

async def llm_extract(transcript: str, today: str) -> dict:
    """Use Gemini to extract structured JSON from transcript."""
    if not GEMINI_API_KEY:
        return _fallback_extract(transcript, today)
    
    prompt = EXTRACT_SYSTEM.replace("{today}", today) + f"\n\nTranscript: {transcript}"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 512},
    }
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            r = await client.post(url, json=payload)
            r.raise_for_status()
            data = r.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        # Strip markdown code blocks if present
        text = re.sub(r"```json\s*|\s*```", "", text).strip()
        return json.loads(text)
    except Exception:
        return _fallback_extract(transcript, today)

def _fallback_extract(transcript: str, today_str: str) -> dict:
    """Rule-based fallback when LLM is unavailable."""
    t = transcript.lower()
    result = {
        "req_type": "equipment",
        "equipment_types": [],
        "labour_count": None,
        "task": None,
        "crop": None,
        "date": "tomorrow",
        "time_slot": None,
        "area_value": None,
        "area_unit": "bigha",
        "duration": 1,
        "location": None,
        "language": "hi",
    }
    # Detect req_type
    if any(w in t for w in ["log","mazdoor","aadmi","kaamgar","workers","labour"]):
        result["req_type"] = "labour"
    # Equipment
    for eq in ["tractor","rotavator","sprayer","thresher"]:
        if eq in t:
            result["equipment_types"].append(eq)
    for syn, canon in SYNONYMS.items():
        if syn in t and canon in ["tractor","rotavator","sprayer","thresher"]:
            if canon not in result["equipment_types"]:
                result["equipment_types"].append(canon)
    # Labour count
    nums = re.findall(r'\d+', t)
    if nums:
        n = int(nums[0])
        if result["req_type"] == "labour" and n < 50:
            result["labour_count"] = n
        else:
            result["area_value"] = n
    # Date
    if "aaj" in t or "today" in t:
        result["date"] = "today"
    elif "parson" in t:
        result["date"] = "day_after_tomorrow"
    # Time slot
    if "subah" in t or "morning" in t:
        result["time_slot"] = "morning"
    elif "dopahar" in t or "afternoon" in t:
        result["time_slot"] = "afternoon"
    elif "shaam" in t or "evening" in t:
        result["time_slot"] = "evening"
    # Task
    for syn, canon in SYNONYMS.items():
        if syn in t and canon in ["harvesting","sowing","irrigation","spraying","threshing"]:
            result["task"] = canon
    # Crop
    for crop in ["dhan","paddy","gehun","wheat","makka","corn","ganna","sugarcane"]:
        if crop in t:
            result["crop"] = crop
            break
    return result

def resolve_date(date_str: str) -> str:
    today = date.today()
    if date_str == "today":
        return today.isoformat()
    elif date_str == "tomorrow":
        return (today + timedelta(days=1)).isoformat()
    elif date_str == "day_after_tomorrow":
        return (today + timedelta(days=2)).isoformat()
    elif date_str and re.match(r"\d{4}-\d{2}-\d{2}", date_str):
        return date_str
    return (today + timedelta(days=1)).isoformat()

# ── Matching engine ────────────────────────────────────────────────────────────
def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1))*math.cos(math.radians(lat2))*math.sin(dlon/2)**2
    return R * 2 * math.asin(math.sqrt(a))

def find_equipment_matches(conn, equipment_types: list, lat: float, lon: float, radius_km: float = 10) -> list:
    matches = []
    c = conn.cursor()
    for eq_type in equipment_types:
        rows = c.execute("""
            SELECT e.id as eq_id, e.type, e.daily_rate, e.owner_id,
                   u.name, u.language, u.lat, u.lon, u.village, u.phone
            FROM equipment e JOIN users u ON e.owner_id = u.id
            WHERE e.type=? AND e.available=1
        """, (eq_type,)).fetchall()
        for row in rows:
            dist = haversine_km(lat, lon, row["lat"], row["lon"])
            if dist <= radius_km:
                matches.append({**dict(row), "distance_km": round(dist, 1)})
    return matches

def find_labour_matches(conn, task: str, count: int, lat: float, lon: float, radius_km: float = 10) -> list:
    matches = []
    c = conn.cursor()
    rows = c.execute("""
        SELECT lg.id as group_id, lg.size, lg.daily_rate, lg.lead_id,
               u.name, u.language, u.lat, u.lon, u.village, u.phone
        FROM labour_groups lg JOIN users u ON lg.lead_id = u.id
        WHERE lg.available=1
    """).fetchall()
    for row in rows:
        tasks = row["size"]  # repurpose - actually check task column
        dist = haversine_km(lat, lon, row["lat"], row["lon"])
        if dist <= radius_km and row["size"] >= count:
            matches.append({**dict(row), "distance_km": round(dist, 1)})
    return matches

# ── TTS text builder ───────────────────────────────────────────────────────────
CONFIRMATION_TEMPLATES = {
    "en": {
        "labour": "You need {count} workers for {task} on {date}. Is this correct? Say yes or no.",
        "equipment": "You need {eq} for {area} on {date} {slot}. Is this correct? Say yes or no."
    },
    "hi": {
        "labour": "Aapko {date} {count} log chahiye {task} ke liye. Sahi hai? Haan ya nahi bolein.",
        "equipment": "Aapko {date} {slot} {eq} chahiye, {area} ke liye. Sahi hai? Haan ya nahi bolein."
    },
    "bn": {
        "labour": "আপনার {date} {task}-এর জন্য {count} জন শ্রমিক প্রয়োজন। সঠিক কি? হ্যাঁ বা না বলুন।",
        "equipment": "আপনার {date} {slot} {area}-র জন্য {eq} প্রয়োজন। সঠিক কি? হ্যাঁ বা না বলুন।"
    },
    "mr": {
        "labour": "तुम्हाला {date} {task} साठी {count} मजूर हवे आहेत. योग्य आहे का? होय किंवा नाही म्हणा.",
        "equipment": "तुम्हाला {date} {slot} {area} साठी {eq} हवे आहे. योग्य आहे का? होय किंवा नाही म्हणा."
    },
    "ta": {
        "labour": "உங்களுக்கு {date} {task}-க்கு {count} தொழிலாளர்கள் தேவை. சரியா? ஆம் அல்லது இல்லை என்று சொல்லுங்கள்.",
        "equipment": "உங்களுக்கு {date} {slot} {area}-க்கு {eq} தேவை. சரியா? ஆம் அல்லது இல்லை என்று சொல்லுங்கள்."
    },
    "te": {
        "labour": "మీకు {date} {task} కోసం {count} మంది కూలీలు కావాలి. సరైనదేనా? అవును లేదా కాదు అని చెప్పండి.",
        "equipment": "మీకు {date} {slot} {area} కోసం {eq} కావాలి. సరైనదేనా? అవును లేదా కాదు అని చెప్పండి."
    },
    "kn": {
        "labour": "ನಿಮಗೆ {date} {task} ಗಾಗಿ {count} ಕೂಲಿಗಳು ಬೇಕು. ಸರಿಯೇ? ಹೌದು ಅಥವಾ ಇಲ್ಲ ಎಂದು ಹೇಳಿ.",
        "equipment": "ನಿಮಗೆ {date} {slot} {area} ಗಾಗಿ {eq} ಬೇಕು. ಸರಿಯೇ? ಹೌದು ಅಥವಾ ಇಲ್ಲ ಎಂದು ಹೇಳಿ."
    },
    "ml": {
        "labour": "നിങ്ങൾക്ക് {date} {task}-ന് {count} തൊഴിലാളികളെ വേണം. ശരിയാണോ? അതെ അല്ലെങ്കിൽ അല്ല എന്ന് പറയൂ.",
        "equipment": "നിങ്ങൾക്ക് {date} {slot} {area}-ന് {eq} വേണം. ശരിയാണോ? അതെ അല്ലെങ്കിൽ അല്ല എന്ന് പറയൂ."
    },
    "gu": {
        "labour": "તમને {date} {task} માટે {count} મજૂરો જોઈએ છે. બરાબર છે? હા કે ના કહો.",
        "equipment": "તમને {date} {slot} {area} માટે {eq} જોઈએ છે. બરાબર છે? હા કે ના કહો."
    },
    "pa": {
        "labour": "ਤੁਹਾਨੂੰ {date} {task} ਲਈ {count} ਮਜ਼ਦੂਰ ਚਾਹੀਦੇ ਹਨ। ਸਹੀ ਹੈ? ਹਾਂ ਜਾਂ ਨਹੀਂ ਬੋਲੋ।",
        "equipment": "ਤੁਹਾਨੂੰ {date} {slot} {area} ਲਈ {eq} ਚਾਹੀਦਾ ਹੈ। ਸਹੀ ਹੈ? ਹਾਂ ਜਾਂ ਨਹੀਂ ਬੋਲੋ।"
    },
    "or": {
        "labour": "ଆପଣଙ୍କୁ {date} {task} ପାଇଁ {count} ଶ୍ରମିକ ଦରକାର। ଠିକ ଅଛି କି? ହଁ ବା ନା କୁହନ୍ତୁ।",
        "equipment": "ଆପଣଙ୍କୁ {date} {slot} {area} ପାଇଁ {eq} ଦରକାର। ଠିକ ଅଛି କି? ହଁ ବା ନା କୁହନ୍ତୁ।"
    },
    "as": {
        "labour": "আপোনাক {date} {task}ৰ বাবে {count} জন শ্ৰমিক লাগে। শুদ্ধ নে? হয় বা নহয় কওক।",
        "equipment": "আপোনাক {date} {slot} {area}ৰ বাবে {eq} লাগে। শুদ্ধ নে? হয় বা নহয় কওক।"
    },
    "ur": {
        "labour": "آپ کو {date} {task} کے لیے {count} افراد چاہیے۔ کیا یہ درست ہے؟ ہاں یا نہیں بولیں۔",
        "equipment": "آپ کو {date} {slot} {area} کے لیے {eq} چاہیے۔ کیا یہ درست ہے؟ ہاں یا نہیں بولیں۔"
    }
}

def build_confirmation_text(extracted: dict, lang: str = "hi") -> str:
    """Build the confirmation prompt text in requested language."""
    lang_code = (lang or "en").lower().split("-")[0]
    tmpl = CONFIRMATION_TEMPLATES.get(lang_code) or CONFIRMATION_TEMPLATES.get("en")
    
    eq = ", ".join(extracted.get("equipment_types", [])) or "equipment"
    area_val = extracted.get("area_value", "")
    area_unit = extracted.get("area_unit", "bigha")
    area = f"{area_val} {area_unit}" if area_val else ""
    slot = extracted.get("time_slot", "")
    date_str = extracted.get("date", "tomorrow")
    
    if extracted.get("req_type") == "labour":
        count = extracted.get("labour_count", 2)
        task = extracted.get("task", "farm work")
        return tmpl["labour"].format(date=date_str, count=count, task=task)
    else:
        return tmpl["equipment"].format(date=date_str, slot=slot, eq=eq, area=area)

def build_offer_text(offer: dict, farmer_name: str = "", lang: str = "hi") -> str:
    lang_code = (lang or "en").lower().split("-")[0]
    name = offer.get("name", "Owner")
    time_ = offer.get("proposed_time", "")
    rate = offer.get("rate", 0)
    unit = offer.get("rate_unit", "bigha")
    total = offer.get("total_amount", 0)
    if lang_code == "en":
        return f"{name} can arrive at {time_}. Rate is ₹{rate} per {unit}, total ₹{total}. Accept?"
    elif lang_code == "bn":
        return f"{name} {time_}-এ আসতে পারেন। রেট ₹{rate} প্রতি {unit}, মোট ₹{total}। গ্রহণ করবেন?"
    elif lang_code == "mr":
        return f"{name} {time_} येऊ शकतात. दर ₹{rate} प्रति {unit}, एकूण ₹{total}. मान्य आहे?"
    elif lang_code == "ta":
        return f"{name} {time_}-க்கு வர முடியும். கட்டணம் ₹{rate} / {unit}, மொத்தம் ₹{total}. ஏற்கிறீர்களா?"
    elif lang_code == "te":
        return f"{name} {time_}కి రాగలరు. రేటు ₹{rate} / {unit}, మొత్తం ₹{total}. అంగీకరిస్తారా?"
    return f"{name} {time_} aa sakte hain. ₹{rate} per {unit}, kul ₹{total}. Manzoor hai?"

# ── API Routes ──────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def root():
    with open(os.path.join(FRONTEND_DIR, "templates", "index.html"), "r", encoding="utf-8") as f:
        content = f.read()
    return HTMLResponse(
        content=content,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        }
    )

@app.get("/health")
async def health():
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}

# ── Local Audio Transcription Endpoint (Faster-Whisper) ──────────────────────
_whisper_model = None

def get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        try:
            from faster_whisper import WhisperModel
            _whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8", cpu_threads=4)
        except Exception as e:
            print("Failed to load local WhisperModel:", e)
    return _whisper_model

@app.post("/api/voice/transcribe-audio")
async def transcribe_audio(file: UploadFile = File(...), language: Optional[str] = Form(None)):
    """Transcribe microphone audio using local Faster-Whisper (100% offline & local)."""
    import tempfile
    try:
        content = await file.read()
        suffix = os.path.splitext(file.filename or "")[1] or ".webm"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        model = get_whisper_model()
        if not model:
            return {"error": "Local whisper model could not be loaded", "transcript": ""}

        # If language is 'en' or not specified, let Whisper auto-detect to allow Hinglish/Hindi
        lang_hint = None
        if language and len(language) == 2 and language.lower() not in ['en', 'hi']:
            lang_hint = language.lower()

        farm_prompt = (
            "KisanSaathi agriculture farm equipment: tractor, sprayer, rotavator, thresher, "
            "labour, workers, harvesting, sowing, spraying, bigha, acre, kal subah, mazdoor."
        )
        segments, info = model.transcribe(
            tmp_path,
            beam_size=1,
            language=lang_hint,
            initial_prompt=farm_prompt,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=250)
        )
        text = " ".join([s.text.strip() for s in segments]).strip()

        try:
            os.remove(tmp_path)
        except Exception:
            pass

        # Apply synonym normalization
        normalized = text
        for syn, canon in SYNONYMS.items():
            normalized = re.sub(re.escape(syn), canon, normalized, flags=re.IGNORECASE)

        return {
            "transcript": normalized,
            "raw_text": text,
            "language": info.language,
            "confidence": round(info.language_probability, 2)
        }
    except Exception as e:
        print("transcribe_audio error:", e)
        return {"error": str(e), "transcript": ""}

# ── STT endpoint ───────────────────────────────────────────────────────────────
class STTRequest(BaseModel):
    audio_base64: str
    language: str = "hi"
    session_id: str = ""

@app.post("/api/stt")
async def speech_to_text(req: STTRequest):
    """Transcribe audio. Returns {transcript, confidence, language}."""
    result = await bhashini_asr(req.audio_base64, req.language)
    
    # Apply synonym normalization
    if result.get("transcript"):
        t = result["transcript"]
        for syn, canon in SYNONYMS.items():
            t = re.sub(re.escape(syn), canon, t, flags=re.IGNORECASE)
        result["normalized"] = t
    
    # Log to DB
    conn = get_db()
    conn.execute(
        "INSERT INTO transcript_log (session_id,step,raw_input,detected_lang,confidence,transcript,created_at) VALUES (?,?,?,?,?,?,?)",
        (req.session_id, "stt", req.audio_base64[:50]+"...", result.get("language"), result.get("confidence"), result.get("transcript"), datetime.utcnow().isoformat())
    )
    conn.commit()
    conn.close()
    return result

# ── Extract endpoint ───────────────────────────────────────────────────────────
class ExtractRequest(BaseModel):
    transcript: str
    language: str = "hi"
    session_id: str = ""

@app.post("/api/extract")
async def extract_intent(req: ExtractRequest):
    """Extract structured intent from transcript."""
    today_str = date.today().isoformat()
    extracted = await llm_extract(req.transcript, today_str)
    extracted["date"] = resolve_date(extracted.get("date", "tomorrow"))
    
    # Validate implausible values
    warnings = []
    if extracted.get("area_value") and extracted["area_value"] > IMPLAUSIBLE["area_max_bigha"]:
        warnings.append("area_too_large")
        extracted["area_value"] = None
    
    # Build confirmation text
    confirm_text = build_confirmation_text(extracted, req.language)
    
    conn = get_db()
    conn.execute(
        "INSERT INTO transcript_log (session_id,step,transcript,extracted_json,tts_text,detected_lang,created_at) VALUES (?,?,?,?,?,?,?)",
        (req.session_id, "extract", req.transcript, json.dumps(extracted, ensure_ascii=False), confirm_text, req.language, datetime.utcnow().isoformat())
    )
    conn.commit()
    conn.close()
    
    return {"extracted": extracted, "confirm_text": confirm_text, "warnings": warnings}

# ── TTS endpoint ───────────────────────────────────────────────────────────────
class TTSRequest(BaseModel):
    text: str
    language: str = "hi"
    gender: str = "female"

@app.post("/api/tts")
async def text_to_speech(req: TTSRequest):
    """Generate TTS audio. Returns base64 WAV or null (use browser TTS as fallback)."""
    audio_b64 = await bhashini_tts(req.text, req.language, req.gender)
    return {"audio_base64": audio_b64, "text": req.text, "language": req.language}

# ── Create request ─────────────────────────────────────────────────────────────
class CreateRequestBody(BaseModel):
    farmer_id: str
    extracted: dict
    lat: float = 27.18
    lon: float = 82.95

@app.post("/api/request/create")
async def create_request(body: CreateRequestBody):
    """Create a new equipment/labour request and find matches."""
    conn = get_db()
    req_id = "req_" + uuid.uuid4().hex[:8]
    ex = body.extracted
    
    conn.execute("""
        INSERT INTO requests VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        req_id, body.farmer_id,
        ex.get("req_type","equipment"),
        json.dumps(ex.get("equipment_types",[])),
        ex.get("labour_count"),
        ex.get("task"),
        ex.get("crop"),
        ex.get("date"),
        ex.get("time_slot"),
        ex.get("area_value"),
        ex.get("area_unit","bigha"),
        ex.get("duration",1),
        ex.get("location",""),
        body.lat, body.lon,
        "open",
        datetime.utcnow().isoformat(),
        None, None, None
    ))
    conn.commit()
    
    # Find matches
    radius = 10
    if ex.get("req_type") == "labour":
        matches = find_labour_matches(conn, ex.get("task",""), ex.get("labour_count",1), body.lat, body.lon, radius)
    else:
        matches = find_equipment_matches(conn, ex.get("equipment_types",[]), body.lat, body.lon, radius)
    
    conn.close()
    return {
        "request_id": req_id,
        "matches_found": len(matches),
        "matches": matches[:5],
        "radius_km": radius,
        "message_hi": f"Teen malik ko bhej diya. Jawab aate hi bataunga." if len(matches) >= 3
                      else f"{len(matches)} malik ko bhej diya." if matches
                      else "Abhi koi malik nahi mila. 20 km tak dhundh rahe hain.",
    }

# ── Submit offer (owner side) ──────────────────────────────────────────────────
class OfferBody(BaseModel):
    request_id: str
    responder_id: str
    proposed_time: str = "subah 7 baje"
    rate: float = 1200.0
    rate_unit: str = "bigha"
    transcript: str = ""

@app.post("/api/offer/submit")
async def submit_offer(body: OfferBody):
    conn = get_db()
    req = conn.execute("SELECT * FROM requests WHERE id=?", (body.request_id,)).fetchone()
    if not req:
        raise HTTPException(404, "Request not found")
    
    # Calculate total
    area = req["area_value"] or 1
    if body.rate_unit == "bigha":
        total = body.rate * area
    elif body.rate_unit == "day":
        total = body.rate * req["duration"]
    else:
        total = body.rate

    # Validate implausible rate
    if body.rate > IMPLAUSIBLE["rate_per_bigha_max"]:
        conn.close()
        return {"error": "implausible_rate", "message": "Rate bahut zyada hai, dobara bolein."}
    
    offer_id = "off_" + uuid.uuid4().hex[:8]
    conn.execute("""
        INSERT INTO offers VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        offer_id, body.request_id, body.responder_id, "owner",
        body.proposed_time, body.rate, body.rate_unit, round(total, 2),
        "pending", 1, body.transcript, datetime.utcnow().isoformat()
    ))
    conn.commit()
    
    responder = conn.execute("SELECT * FROM users WHERE id=?", (body.responder_id,)).fetchone()
    name = responder["name"] if responder else "Malik"
    offer_text = f"{name} {body.proposed_time} aa sakte hain. ₹{body.rate} per {body.rate_unit}, kul ₹{round(total,2)}. Manzoor hai?"
    conn.close()
    
    return {"offer_id": offer_id, "total": total, "offer_text_hi": offer_text}

# ── Respond to offer (farmer side) ────────────────────────────────────────────
class OfferResponseBody(BaseModel):
    offer_id: str
    farmer_id: str
    response: str  # "accept" | "reject" | "counter"
    counter_time: Optional[str] = None
    counter_rate: Optional[float] = None
    transcript: str = ""

@app.post("/api/offer/respond")
async def respond_to_offer(body: OfferResponseBody):
    conn = get_db()
    offer = conn.execute("SELECT * FROM offers WHERE id=?", (body.offer_id,)).fetchone()
    if not offer:
        raise HTTPException(404, "Offer not found")
    
    if offer["round"] >= 3 and body.response == "counter":
        conn.close()
        return {
            "status": "negotiation_limit",
            "message_hi": "Aap dono seedhe baat kar lijiye.",
            "show_call_button": True,
        }
    
    if body.response == "accept":
        # Create booking
        booking_id = "bkg_" + uuid.uuid4().hex[:8]
        req = conn.execute("SELECT * FROM requests WHERE id=?", (offer["request_id"],)).fetchone()
        conn.execute("""
            INSERT INTO bookings VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, (
            booking_id, offer["request_id"], body.offer_id,
            body.farmer_id, offer["responder_id"],
            datetime.utcnow().isoformat(), 0, "confirmed", None, None, None
        ))
        conn.execute("UPDATE offers SET status='accepted' WHERE id=?", (body.offer_id,))
        conn.execute("UPDATE requests SET status='confirmed' WHERE id=?", (offer["request_id"],))
        conn.commit()
        conn.close()
        return {
            "status": "confirmed",
            "booking_id": booking_id,
            "message_hi": f"Booking pakki. {offer['proposed_time']} ke liye.",
        }
    elif body.response == "reject":
        conn.execute("UPDATE offers SET status='rejected' WHERE id=?", (body.offer_id,))
        conn.commit()
        conn.close()
        return {"status": "rejected", "message_hi": "Theek hai, doosra malik dhundh rahe hain."}
    elif body.response == "counter":
        conn.execute("UPDATE offers SET status='counter', round=round+1 WHERE id=?", (body.offer_id,))
        conn.commit()
        conn.close()
        time_msg = f"{body.counter_time} kar sakte hain?" if body.counter_time else ""
        rate_msg = f"₹{body.counter_rate} mein ho jayega?" if body.counter_rate else ""
        return {
            "status": "counter_sent",
            "message_hi": f"Counter bhej diya. {time_msg} {rate_msg}".strip(),
            "relay_to_owner": {"time": body.counter_time, "rate": body.counter_rate}
        }

# ── Complete booking ───────────────────────────────────────────────────────────
class CompleteBody(BaseModel):
    booking_id: str
    payment_amount: float
    rating: int  # 1-5

@app.post("/api/booking/complete")
async def complete_booking(body: CompleteBody):
    if not 1 <= body.rating <= 5:
        raise HTTPException(400, "Rating must be 1-5")
    conn = get_db()
    conn.execute("""
        UPDATE bookings SET status='completed', payment_amount=?, rating=? WHERE id=?
    """, (body.payment_amount, body.rating, body.booking_id))
    conn.execute("""
        UPDATE requests SET status='completed', completed_at=?, payment_amount=?, rating=?
        WHERE id=(SELECT request_id FROM bookings WHERE id=?)
    """, (datetime.utcnow().isoformat(), body.payment_amount, body.rating, body.booking_id))
    conn.commit()
    conn.close()
    return {
        "status": "completed",
        "message_hi": f"Shukriya! Kaam poora hua. {body.rating} star ki rating di gayi.",
    }

# ── List requests ──────────────────────────────────────────────────────────────
@app.get("/api/requests")
async def list_requests(farmer_id: str = "", status: str = ""):
    conn = get_db()
    q = "SELECT * FROM requests WHERE 1=1"
    params = []
    if farmer_id:
        q += " AND farmer_id=?"; params.append(farmer_id)
    if status:
        q += " AND status=?"; params.append(status)
    q += " ORDER BY created_at DESC LIMIT 20"
    rows = [dict(r) for r in conn.execute(q, params).fetchall()]
    conn.close()
    return {"requests": rows}

@app.get("/api/offers/{request_id}")
async def get_offers(request_id: str):
    conn = get_db()
    rows = [dict(r) for r in conn.execute(
        "SELECT o.*, u.name, u.language FROM offers o JOIN users u ON o.responder_id=u.id WHERE o.request_id=? ORDER BY o.created_at DESC",
        (request_id,)
    ).fetchall()]
    conn.close()
    return {"offers": rows}

@app.get("/api/users")
async def list_users(role: str = ""):
    conn = get_db()
    q = "SELECT id,name,role,language,village FROM users"
    params = []
    if role:
        q += " WHERE role=?"; params.append(role)
    rows = [dict(r) for r in conn.execute(q, params).fetchall()]
    conn.close()
    return {"users": rows}

# ── Dev / debug ────────────────────────────────────────────────────────────────
@app.get("/api/debug/transcript_log")
async def get_transcript_log(session_id: str = "", limit: int = 20):
    conn = get_db()
    q = "SELECT * FROM transcript_log"
    params = []
    if session_id:
        q += " WHERE session_id=?"; params.append(session_id)
    q += f" ORDER BY created_at DESC LIMIT {limit}"
    rows = [dict(r) for r in conn.execute(q, params).fetchall()]
    conn.close()
    return {"logs": rows}

@app.get("/api/metrics")
async def get_metrics():
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
    confirmed = conn.execute("SELECT COUNT(*) FROM requests WHERE status='confirmed'").fetchone()[0]
    completed = conn.execute("SELECT COUNT(*) FROM requests WHERE status='completed'").fetchone()[0]
    offered = conn.execute("SELECT COUNT(DISTINCT request_id) FROM offers").fetchone()[0]
    avg_rating = conn.execute("SELECT AVG(rating) FROM bookings WHERE rating IS NOT NULL").fetchone()[0]
    conn.close()
    return {
        "total_requests": total,
        "confirmed": confirmed,
        "completed": completed,
        "offered": offered,
        "avg_rating": round(avg_rating or 0, 2),
        "offer_rate_pct": round(offered/total*100, 1) if total else 0,
        "booking_rate_pct": round(confirmed/total*100, 1) if total else 0,
    }

# ── Demo phrases ───────────────────────────────────────────────────────────────
DEMO_PHRASES = [
    {"id":"d1","lang":"hi","label":"Hindi – Equipment","text":"Mujhe kal subah tractor aur rotavator chahiye, do bigha ke liye.","extracted":{"req_type":"equipment","equipment_types":["tractor","rotavator"],"labour_count":None,"task":None,"crop":None,"date":"tomorrow","time_slot":"morning","area_value":2,"area_unit":"bigha","duration":1,"location":None,"language":"hi"}},
    {"id":"d2","lang":"hi","label":"Hindi – Labour","text":"Mujhe kal chaar log chahiye dhan katai ke liye.","extracted":{"req_type":"labour","equipment_types":[],"labour_count":4,"task":"harvesting","crop":"dhan","date":"tomorrow","time_slot":None,"area_value":None,"area_unit":"bigha","duration":1,"location":None,"language":"hi"}},
    {"id":"d3","lang":"mr","label":"Marathi – Equipment","text":"Mala उद्या सकाळी ट्रॅक्टर हवा आहे, दोन बिघा साठी.","extracted":{"req_type":"equipment","equipment_types":["tractor"],"labour_count":None,"task":None,"crop":None,"date":"tomorrow","time_slot":"morning","area_value":2,"area_unit":"bigha","duration":1,"location":None,"language":"mr"}},
    {"id":"d4","lang":"bn","label":"Bengali – Labour","text":"আমার কাল চারজন মানুষ দরকার ধান কাটার জন্য।","extracted":{"req_type":"labour","equipment_types":[],"labour_count":4,"task":"harvesting","crop":"dhan","date":"tomorrow","time_slot":None,"area_value":None,"area_unit":"bigha","duration":1,"location":None,"language":"bn"}},
]

@app.get("/api/demo/phrases")
async def demo_phrases():
    return {"phrases": DEMO_PHRASES}

@app.post("/api/demo/run/{phrase_id}")
async def demo_run(phrase_id: str):
    phrase = next((p for p in DEMO_PHRASES if p["id"] == phrase_id), None)
    if not phrase:
        raise HTTPException(404, "Demo phrase not found")
    extracted = phrase["extracted"].copy()
    extracted["date"] = resolve_date(extracted["date"])
    confirm = build_confirmation_text(extracted, phrase["lang"])
    return {
        "transcript": phrase["text"],
        "language": phrase["lang"],
        "confidence": 0.95,
        "extracted": extracted,
        "confirm_text": confirm,
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
