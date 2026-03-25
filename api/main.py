import os
from fastapi import FastAPI, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import List, Dict, Any
import pymongo
from dotenv import load_dotenv

from models.hf_models import AIModels
from api.rag import RAGPipeline
from utils.pdf_parser import extract_text_from_pdf, chunk_text
from utils.date_utils import normalize_date
from passlib.context import CryptContext
import hashlib

try:
    from google_calendar import authenticate_google, create_event, get_gmail_service, fetch_emails
    HAS_GOOGLE_AUTH = True
except ImportError:
    print("⚠️ Google Calendar dependencies not fully configured. Skipping calendar integration.")
    HAS_GOOGLE_AUTH = False

load_dotenv()

app = FastAPI(title="AI Productivity Assistant API")

# Password hashing - Using PBKDF2-SHA256 to avoid bcrypt's 72-byte limit
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

def hash_password(password):
    return pwd_context.hash(str(password))

def verify_password(password, hashed):
    return pwd_context.verify(str(password), hashed)

# Models
class AuthRequest(BaseModel):
    email: str
    password: str

# Initialize models and DB
ai_models = AIModels()
rag = RAGPipeline()

# MongoDB Fallback Logic
class MockCollection:
    def __init__(self):
        self._data = []
    def insert_one(self, doc):
        doc['_id'] = len(self._data)
        self._data.append(doc)
        class Result:
            def __init__(self, id): self.inserted_id = id
        return Result(doc['_id'])
    def find(self, filter={}, projection={}):
        return [dict(d) for d in self._data]
    def find_one(self, filter):
        for doc in self._data:
            match = True
            for k, v in filter.items():
                if doc.get(k) != v:
                    match = False
                    break
            if match: return dict(doc)
        return None
    def update_one(self, filter, update):
        user = self.find_one(filter)
        if user and "$set" in update:
            user.update(update["$set"])
            return True
        return False

def get_db():
    try:
        uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
        client = pymongo.MongoClient(uri, serverSelectionTimeoutMS=2000)
        client.admin.command('ping')
        db = client["productivity_assistant"]
        return db["tasks"], db["documents"], db["users"], True
    except Exception as e:
        print(f"⚠️ MongoDB Connection Failed: {e}")
        return MockCollection(), MockCollection(), MockCollection(), False

tasks_collection, docs_collection, users_collection, is_mongo = get_db()
if is_mongo:
    print("✅ Connected to MongoDB")
else:
    print("⚠️ Using in-memory storage fallback.")

# --- Auth APIs ---
@app.post("/signup")
def signup(request: AuthRequest):
    try:
        email = request.email
        password = request.password
        print(f"DEBUG - Attempting signup for: {email}")
        print(f"DEBUG - Password length: {len(password)}")
        
        if users_collection.find_one({"email": email}):
            raise HTTPException(status_code=400, detail="User already exists")
        
        hashed = hash_password(password)
        users_collection.insert_one({
            "email": email,
            "password": hashed,
            "google_connected": False,
            "token": None
        })
        print(f"DEBUG - Signup successful for: {email}")
        return {"status": "user created"}
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        print(f"ERROR in signup: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")

@app.post("/login")
def login(request: AuthRequest):
    try:
        email = request.email
        password = request.password
        print(f"DEBUG - Attempting login for: {email}")
        print(f"DEBUG - Password length: {len(password)}")
        
        user = users_collection.find_one({"email": email})
        if not user or not verify_password(password, user["password"]):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        print(f"DEBUG - Login successful for: {email}")
        return {"status": "success", "email": email}
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        print(f"ERROR in login: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/google_auth")
def google_auth(email: str):
    user = users_collection.find_one({"email": email})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    service = authenticate_google()
    if service:
        users_collection.update_one(
            {"email": email},
            {"$set": {"google_connected": True}}
        )
        return {"status": "connected"}
    return {"status": "failed"}

class TextPrompt(BaseModel):
    text: str

class Task(BaseModel):
    task: str
    deadline: str

class ScheduleRequest(BaseModel):
    tasks: List[Task]

@app.post("/ingest")
async def ingest_document(text: str = None, filename: str = "manual_input"):
    """Ingests text or PDF content into the RAG system."""
    if not text:
        raise HTTPException(status_code=400, detail="No text provided")
    
    chunks = chunk_text(text)
    rag.add_documents(chunks)
    
    # Store metadata
    try:
        res = docs_collection.insert_one({
            "filename": filename,
            "content_length": len(text),
            "num_chunks": len(chunks)
        })
        doc_id = str(res.inserted_id)
    except Exception:
        doc_id = "mock_id"
    
    return {"status": "success", "doc_id": doc_id, "chunks": len(chunks)}

@app.post("/summarize")
async def summarize(text: str = None):
    """Summarizes the current RAG context or a specific text."""
    if text:
        # Summarize provided text directly
        summary = ai_models.summarize_content(text)
        return {"summary": summary}
        
    if not rag.chunks:
        raise HTTPException(status_code=400, detail="No documents ingested")
    
    # Summarize more context (up to 10 chunks) for a better overview
    context = "\n".join(rag.chunks[:10])
    summary = ai_models.summarize_content(context)
    return {"summary": summary}

@app.post("/extract_tasks")
async def extract_tasks():
    """Extracts tasks from the ingested content."""
    try:
        if not rag.chunks:
            raise HTTPException(status_code=400, detail="No documents ingested")
        
        full_text = "\n".join(rag.chunks)
        tasks = ai_models.extract_tasks(full_text)
        
        # Normalize dates and save
        for task in tasks:
            if not isinstance(task, dict): continue
            task["deadline"] = normalize_date(task.get("deadline", ""))
            task["status"] = "pending"
            try:
                tasks_collection.insert_one(task)
            except Exception as e:
                print(f"Error saving task to collection: {e}")
                
        return {"tasks": tasks}
    except Exception as e:
        print(f"Internal error in extract_tasks: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/tasks")
async def get_tasks():
    """Retrieves all tasks."""
    try:
        data = list(tasks_collection.find({}, {"_id": 0}))
        # Ensure _id is removed (since mock find might include it)
        for item in data:
            if "_id" in item:
                del item["_id"]
        return {"tasks": data}
    except Exception as e:
        print(f"Error fetching tasks: {e}")
        return {"tasks": []}

@app.post("/schedule_ready")
async def schedule_ready(request: ScheduleRequest):
    """Prepares task data for Google Calendar integration."""
    # In a real app, this would format the data for the Google Calendar API
    prepared_data = []
    for task in request.tasks:
        prepared_data.append({
            "summary": task.task,
            "start": {"date": task.deadline},
            "end": {"date": task.deadline}, # Simple one-day event
            "description": "Generated by AI Productivity Assistant"
        })
    
    return {"status": "ready", "calendar_json": prepared_data}

@app.post("/schedule_event")
async def schedule_event(request: ScheduleRequest, email: str = None):
    """Schedules events directly to Google Calendar."""
    if not HAS_GOOGLE_AUTH:
        raise HTTPException(status_code=500, detail="Google Auth is not configured.")
    
    if email:
        user = users_collection.find_one({"email": email})
        if not user or not user.get("google_connected"):
            raise HTTPException(status_code=403, detail="Connect Google first")
    
    try:
        service = authenticate_google()
        if not service:
            raise HTTPException(status_code=500, detail="Failed to authenticate with Google.")
        
        created_links = []
        for task in request.tasks:
            # Format deadline to ISO 8601 if needed
            # For simplicity, we assume deadline is YYYY-MM-DD
            event = {
                "summary": task.task,
                "description": "Generated by AI Productivity Assistant",
                "start": {
                    "dateTime": f"{task.deadline}T09:00:00",
                    "timeZone": "Asia/Kolkata" # Adjust as needed
                },
                "end": {
                    "dateTime": f"{task.deadline}T10:00:00",
                    "timeZone": "Asia/Kolkata"
                },
                "reminders": {
                    "useDefault": False,
                    "overrides": [
                        {"method": "popup", "minutes": 30}
                    ]
                }
            }
            
            link = create_event(service, event)
            if link:
                created_links.append(link)
        
        return {"status": "success", "events": created_links}
    except Exception as e:
        print(f"Error in schedule_event: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/sync_gmail")
async def sync_gmail(email: str = None):
    """Fetches, scores, and filters recent emails."""
    if not HAS_GOOGLE_AUTH:
        raise HTTPException(status_code=500, detail="Google Auth is not configured.")
    
    if email:
        user = users_collection.find_one({"email": email})
        if not user or not user.get("google_connected"):
            raise HTTPException(status_code=403, detail="Connect Google first")
    
    try:
        service = get_gmail_service()
        if not service:
            raise HTTPException(status_code=500, detail="Failed to build Gmail service.")
        
        emails = fetch_emails(service, max_results=20)
        if not emails:
            return {"status": "success", "message": "No emails found.", "top_emails": []}
        
        processed_emails = []
        for email in emails:
            text = f"Subject: {email['subject']}\nBody: {email['body']}"
            result = ai_models.smart_email_filter(text)
            
            if result:
                # Add original subject for reference
                result["subject"] = email["subject"]
                processed_emails.append(result)
        
        # Sort by priority score
        processed_emails = sorted(
            processed_emails,
            key=lambda x: x.get("priority_score", 0),
            reverse=True
        )
        
        # Filter top important emails (score > 60) and limit to top 5
        top_emails = [
            email for email in processed_emails
            if email.get("priority_score", 0) > 60
        ][:5]
        
        # Bonus: Automatically ingest high-priority emails (> 75) into RAG pipeline
        for email in top_emails:
            if email.get("priority_score", 0) > 75:
                content = f"EMAIL TASK: {email['subject']}\nSummary: {email['summary']}\nDeadline: {email['deadline']}"
                chunks = chunk_text(content)
                rag.add_documents(chunks)
        
        return {"status": "success", "top_emails": top_emails}
    except Exception as e:
        print(f"Error in sync_gmail: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/validate_token")
async def validate_token():
    """Checks if the HF_TOKEN is correctly set."""
    token = os.getenv("HF_TOKEN")
    if not token or "PASTE_YOUR_ACTUAL_TOKEN" in token:
        return {"status": "error", "message": "HF_TOKEN is missing from .env file"}
    return {"status": "ok", "message": f"Token found (starts with {token[:5]}...)"}

if __name__ == "__main__":
    import uvicorn
    # Changed to 8004 to ensure a fresh start and avoid any zombie port issues
    uvicorn.run(app, host="0.0.0.0", port=8004)
