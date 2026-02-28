from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
import requests
import json
import os
from dotenv import load_dotenv
import logging
import time
from fastapi.middleware.cors import CORSMiddleware



load_dotenv()
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict later in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
SECRET_KEY = os.getenv("INTERNAL_SECRET_KEY")
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"


def fallback_guidance():
    return {
        "severity": "unknown",
        "steps": [
            "Call emergency services immediately.",
            "Ensure the area is safe.",
            "Provide first aid if trained.",
            "Do not leave the person alone."
        ],
        "note": "AI service temporarily unavailable. Showing standard emergency protocol."
    }

def fallback_welfare_check():
    return {
        "check_in_message": "We’re checking in to see how you are doing after the recent emergency.",
        "status_question": "Are you safe and recovering well?",
        "suggested_next_steps": [
            "Seek medical help if symptoms persist.",
            "Reach out to a trusted person if you need support."
        ],
        "note": "AI service temporarily unavailable. Showing standard follow-up protocol."
    }


def generate_guidance_logic(crisisType, latitude, longitude, answers):

    prompt = f"""
    You are an emergency triage assistant.

    Crisis Type: {crisisType}
    Location: Latitude {latitude}, Longitude {longitude}
    User Responses: {answers}

    Respond STRICTLY in this JSON format:

    {{
      "severity": "critical | moderate | low",
      "steps": [
        "step 1",
        "step 2",
        "step 3"
      ]
    }}

    Rules:
    - Maximum 5 steps.
    - Each step must be short and actionable.
    - Do NOT diagnose.
    - Do NOT assume age, gender, or personal details unless explicitly provided.
    - Do NOT add explanation outside JSON.
    """

    payload = {
        "contents": [
            {"parts": [{"text": prompt}]}
        ]
    }

    for attempt in range(2):
        try:
            response = requests.post(GEMINI_URL, json=payload, timeout=5)
            result = response.json()

            text_output = result["candidates"][0]["content"]["parts"][0]["text"]
            cleaned = text_output.strip().replace("```json", "").replace("```", "").strip()

            return json.loads(cleaned)

        except Exception as e:
            logging.error(f"Guidance AI attempt {attempt+1} failed: {str(e)}")
            time.sleep(1)

    return fallback_guidance()
    
def generate_welfare_check_logic(crisisType, latitude, longitude, answers):

    prompt = f"""
    24 hours have passed since an emergency.

    Crisis Type: {crisisType}
    Location: Latitude {latitude}, Longitude {longitude}
    Initial Condition: {answers}

    You are a calm and caring follow-up assistant.

    Respond STRICTLY in this JSON format:

    {{
      "check_in_message": "2 short supportive sentences.",
      "status_question": "Ask if the person is safe and recovering.",
      "suggested_next_steps": [
        "Short practical step 1",
        "Short practical step 2"
      ]
    }}

    Rules:
    - Keep tone calm and supportive.
    - Do NOT diagnose.
    - Do NOT assume age, gender, or personal details.
    - Do NOT include markdown.
    - Return only valid JSON.
    """

    payload = {
        "contents": [
            {"parts": [{"text": prompt}]}
        ]
    }

    for attempt in range(2):
        try:
            response = requests.post(GEMINI_URL, json=payload, timeout=5)
            result = response.json()

            text_output = result["candidates"][0]["content"]["parts"][0]["text"]
            cleaned = text_output.strip().replace("```json", "").replace("```", "").strip()

            return json.loads(cleaned)

        except Exception as e:
            logging.error(f"Welfare AI attempt {attempt+1} failed: {str(e)}")
            time.sleep(1)

    return fallback_welfare_check()


class CrisisRequest(BaseModel):
    crisisType: str
    latitude: float
    longitude: float
    answers: dict

class TriageState(BaseModel):
    crisisType: str
    latitude: float
    longitude: float
    answers: dict

class WelfareResponse(BaseModel):
    crisisType: str
    latitude: float
    longitude: float
    answers: dict
    welfare_status: str 

@app.get("/")
def home():
    return {"message": "NearHelp AI (Gemini REST) is running 🚀"}


@app.post("/generate-guidance")
def generate_guidance(data: CrisisRequest):

    if data.latitude is None or data.longitude is None:
        raise HTTPException(status_code=400, detail="Coordinates required.")

    if not data.answers:
        return {"error": "Crisis condition details are required."}

    return generate_guidance_logic(
        data.crisisType,
        data.latitude,
        data.longitude,
        data.answers
    )

@app.post("/generate-call-script")
def generate_call_script(data: CrisisRequest):
    if data.latitude is None or data.longitude is None:
        raise HTTPException(status_code=400, detail="Coordinates required.")

    if not data.answers:
        return {"error": "Crisis condition details are required."}

    prompt = f"""
    You are generating an emergency call script for emergency services.

    Crisis Type: {data.crisisType}
    Condition Details: {data.answers}
    Location Coordinates:
    - Latitude: {data.latitude}
    - Longitude: {data.longitude}

    Return ONLY valid JSON in this format:

    {{
    "priority": "low | moderate | critical",
    "operator_script": "Clear 25-35 word emergency summary ready to read aloud.",
    "key_details": {{
        "crisis_type": "...",
        "location": "...",
        "condition_summary": "..."
    }}
    }}

    Rules:
    - Do NOT include markdown.
    - Do NOT explain.
    - Do NOT assume age, gender, or personal details unless explicitly provided.
    - Return only JSON.
    """

    payload = {
        "contents": [
            {
                "parts": [{"text": prompt}]
            }
        ]
    }

    response = requests.post(GEMINI_URL, json=payload, timeout=5)

    result = response.json()

    try:
        text_output = result["candidates"][0]["content"]["parts"][0]["text"]

        cleaned = text_output.strip()
        cleaned = cleaned.replace("```json", "").replace("```", "").strip()

        structured = json.loads(cleaned)

        return structured
    except:
        return {"error": result}
    
@app.post("/post-debrief")
def post_debrief(data: CrisisRequest):

    prompt = f"""
    The emergency situation has now been handled.

    Crisis Type: {data.crisisType}
    Location Coordinates:
    - Latitude: {data.latitude}
    - Longitude: {data.longitude}
    Initial Condition: {data.answers}

    You are a calm psychological support assistant.

    Return ONLY valid JSON in this format:

    {{
    "emotional_support_message": "Short calming paragraph (2-3 sentences).",
    "normalization": "One sentence explaining stress reactions are normal.",
    "self_check_questions": [
        "Question 1",
        "Question 2",
        "Question 3"
    ],
    "recovery_steps": [
        "Step 1",
        "Step 2",
        "Step 3"
    ],
    "seek_help_advice": "One short sentence encouraging reaching out if needed."
    }}

    Rules:
    - Do NOT diagnose.
    - Do NOT exaggerate.
    - Do NOT include markdown.
    - Do NOT assume age, gender, or personal details unless explicitly provided.
    - Return only valid JSON.
    """

    payload = {
        "contents": [
            {
                "parts": [{"text": prompt}]
            }
        ]
    }

    response = requests.post(GEMINI_URL, json=payload, timeout=5)
    result = response.json()

    try:
        text_output = result["candidates"][0]["content"]["parts"][0]["text"]

        cleaned = text_output.strip()
        cleaned = cleaned.replace("```json", "").replace("```", "").strip()

        structured = json.loads(cleaned)

        return structured

    except:
        return {"error": result}
    

@app.post("/generate-welfare-check")
def generate_welfare_check(
    data: CrisisRequest,
    x_secret_key: str = Header(None)
):

    # Security Check
    if x_secret_key != SECRET_KEY:
        raise HTTPException(status_code=403, detail="Unauthorized request")

    if data.latitude is None or data.longitude is None or not data.answers:
        raise HTTPException(status_code=400, detail="Coordinates required.")

    return generate_welfare_check_logic(
        data.crisisType,
        data.latitude,
        data.longitude,
        data.answers
    )

@app.post("/welfare-response")
def welfare_response(data: WelfareResponse):

    status = data.welfare_status.lower()

    if status == "not_safe":
        return {
            "escalated": True,
            "message": "Immediate support is being reactivated.",
            "guidance": generate_guidance_logic(
                data.crisisType,
                data.latitude,
                data.longitude,
                data.answers
            )
        }

    if status == "not_fully":
        return {
            "escalated": False,
            "message": "Please continue monitoring your condition.",
            "next_step": "If symptoms worsen, seek medical attention immediately."
        }

    return {
        "escalated": False,
        "message": "We're glad you're safe. Take care and reach out if needed."
    }
    
@app.post("/triage-next-step")
def triage_next_step(data: TriageState):

    crisis = data.crisisType.lower()
    answers = data.answers

    # MEDICAL EMERGENCY
    if crisis == "medical":

        if "conscious" not in answers:
            return {
                "next_question": "Is the person conscious?",
                "options": ["Yes", "No", "Not sure"]
            }

        if answers.get("conscious") == "no" and "breathing" not in answers:
            return {
                "next_question": "Is the person breathing?",
                "options": ["Yes", "No", "Not sure"]
            }

        if answers.get("conscious") == "no" and answers.get("breathing") == "no":
            return generate_guidance_logic(
                data.crisisType,
                data.latitude,
                data.longitude,
                data.answers
            )

        if "bleeding" not in answers:
            return {
                "next_question": "Is there any bleeding?",
                "options": ["None", "Minor", "Heavy"]
            }

        if answers.get("bleeding") == "Heavy":
            return generate_guidance_logic(
                data.crisisType,
                data.latitude,
                data.longitude,
                data.answers
            )

        if "chestPain" not in answers:
            return {
                "next_question": "Is the person experiencing chest pain?",
                "options": ["Yes", "No", "Not sure"]
            }

        if "seizure" not in answers:
            return {
                "next_question": "Is the person having seizures?",
                "options": ["Yes", "No", "Not sure"]
            }

        return generate_guidance_logic(
            data.crisisType,
            data.latitude,
            data.longitude,
            data.answers
        )

    # FIRE EMERGENCY
    if crisis == "fire":

        if "flamesVisible" not in answers:
            return {
                "next_question": "Are flames visible?",
                "options": ["Yes", "No"]
            }

        if "smokeVisible" not in answers:
            return {
                "next_question": "Do you see smoke?",
                "options": ["Yes", "No"]
            }

        if "peopleTrapped" not in answers:
            return {
                "next_question": "Are people trapped inside?",
                "options": ["Yes", "No", "Unknown"]
            }

        if answers.get("peopleTrapped") == "Yes":
            return generate_guidance_logic(
                data.crisisType,
                data.latitude,
                data.longitude,
                data.answers
            )

        return generate_guidance_logic(
            data.crisisType,
            data.latitude,
            data.longitude,
            data.answers
        )
    
    # ROAD ACCIDENT
    if crisis == "accident":

        if "conscious" not in answers:
            return {
                "next_question": "Is the injured person conscious?",
                "options": ["Yes", "No", "Not sure"]
            }

        if "bleeding" not in answers:
            return {
                "next_question": "Is there heavy bleeding?",
                "options": ["Yes", "No"]
            }

        if answers.get("bleeding") == "Yes":
            return generate_guidance_logic(
                data.crisisType,
                data.latitude,
                data.longitude,
                data.answers
            )

        if "multipleVictims" not in answers:
            return {
                "next_question": "Are multiple people injured?",
                "options": ["Yes", "No"]
            }

        return generate_guidance_logic(
            data.crisisType,
            data.latitude,
            data.longitude,
            data.answers
        )

    
    # GAS LEAK
    if crisis == "gas_leak":

        if "smellStrong" not in answers:
            return {
                "next_question": "Do you smell strong gas?",
                "options": ["Yes", "No"]
            }

        if "flamePresent" not in answers:
            return {
                "next_question": "Is there any open flame nearby?",
                "options": ["Yes", "No"]
            }

        if answers.get("smellStrong") == "Yes":
            return generate_guidance_logic(
                data.crisisType,
                data.latitude,
                data.longitude,
                data.answers
            )

        return generate_guidance_logic(
            data.crisisType,
            data.latitude,
            data.longitude,
            data.answers
        )

    # PERSONAL THREAT / ASSAULT
    if crisis == "threat":

        if "immediateDanger" not in answers:
            return {
                "next_question": "Are you in immediate physical danger?",
                "options": ["Yes", "No"]
            }

        if answers.get("immediateDanger") == "Yes":
            return generate_guidance_logic(
                data.crisisType,
                data.latitude,
                data.longitude,
                data.answers
            )

        if "safeLocation" not in answers:
            return {
                "next_question": "Are you currently in a safe location?",
                "options": ["Yes", "No"]
            }

        return generate_guidance_logic(
            data.crisisType,
            data.latitude,
            data.longitude,
            data.answers
        )

    # GENERAL / UNKNOWN CRISIS
    if "immediateDanger" not in answers:
        return {
            "next_question": "Is anyone in immediate danger?",
            "options": ["Yes", "No", "Not sure"]
        }

    if answers.get("immediateDanger") == "Yes":
        return generate_guidance_logic(
            data.crisisType,
            data.latitude,
            data.longitude,
            data.answers
        )
    if "injury" not in answers:
        return {
            "next_question": "Is anyone injured?",
            "options": ["Yes", "No"]
        }

    return generate_guidance_logic(
        data.crisisType,
        data.latitude,
        data.longitude,
        data.answers
    )

