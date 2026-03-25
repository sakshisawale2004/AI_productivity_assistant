import streamlit as st
import requests
import json
import os
from utils.pdf_parser import extract_text_from_pdf

# Changed to 8004 to bypass persistent "Port in use" conflicts and ensure fresh code
API_URL = "http://localhost:8004"

st.set_page_config(page_title="AI Productivity Assistant", layout="wide")

# --- Custom Styling ---
st.markdown(f"""
    <style>
    .stApp {{
        background-color: #1c175c;
    }}
    h1, h2, h3, .stTitle {{
        color: #Eb680e !important;
    }}
    /* Default text color for labels and other elements */
    .stMarkdown, .stText, label, p {{
        color: white !important;
    }}

    /* --- FIX: Button Color --- */
    .stButton > button {{
        background-color: #Eb680e !important;
        color: white !important;
        border: none;
    }}

    .stButton > button:hover {{
        background-color: #cf5d0c !important; /* slightly darker on hover */
        color: white !important;
    }}
    </style>
    """, unsafe_allow_html=True)

# --- Authentication Logic ---
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if not st.session_state.logged_in:
    st.title("🔐 Login to AI Productivity Assistant")
    
    auth_mode = st.radio("Choose Mode", ["Login", "Signup"])
    email = st.text_input("Email")
    password = st.text_input("Password", type="password")

    if auth_mode == "Login":
        if st.button("Login"):
            try:
                # Use JSON body instead of query params
                resp = requests.post(
                    f"{API_URL}/login", 
                    json={"email": email, "password": password}
                )
                if resp.status_code == 200:
                    st.session_state.logged_in = True
                    st.session_state.user_email = email
                    st.success("Login successful!")
                    st.rerun()
                else:
                    st.error(f"Invalid email or password. (Status: {resp.status_code})")
            except Exception as e:
                st.error(f"Connection error: {e}")
    else:
        if st.button("Signup"):
            try:
                # Use JSON body instead of query params
                resp = requests.post(
                    f"{API_URL}/signup", 
                    json={"email": email, "password": password}
                )
                if resp.status_code == 200:
                    st.success("User created! You can now login.")
                else:
                    try:
                        error_msg = resp.json().get('detail', 'Unknown error')
                    except:
                        error_msg = resp.text
                    st.error(f"Signup failed: {error_msg}")
            except Exception as e:
                st.error(f"Connection error: {e}")
    st.stop()

# --- Dashboard (Only visible after login) ---
st.title("� AI Productivity Assistant")
st.markdown(f"Welcome, **{st.session_state.user_email}**! Automate your workflows: Summarize, Extract Tasks, and Schedule!")

# Sidebar for configuration
with st.sidebar:
    st.header("Settings")
    
    # Google Connection Status
    st.subheader("🔗 Google Services")
    if st.button("Connect Gmail & Calendar"):
        with st.spinner("Connecting..."):
            try:
                resp = requests.get(f"{API_URL}/google_auth", params={"email": st.session_state.user_email})
                if resp.status_code == 200:
                    st.success("Google Connected Successfully!")
                else:
                    st.error("Google Connection Failed.")
            except Exception as e:
                st.error(f"Error: {e}")

    st.divider()
    
    # Check token status from backend
    try:
        token_status = requests.get(f"{API_URL}/validate_token").json()
        if token_status["status"] == "ok":
            st.success(token_status["message"])
        else:
            st.error(token_status["message"])
    except:
        st.warning("Could not verify token with backend.")

    hf_token = st.text_input("Override HF Token", type="password")
    if hf_token:
        os.environ["HF_TOKEN"] = hf_token
    
    st.info("Ensure the FastAPI backend is running at http://localhost:8000")

# Main Content Area
col1, col2 = st.columns([1, 1])

with col1:
    st.header("📥 Ingestion")
    upload_file = st.file_uploader("Upload a PDF", type=["pdf"])
    
    # Sample text for testing
    if st.button("Use Sample Text with Tasks"):
        st.session_state["text_input"] = """I have a lab report for Biology due by 2026-04-15. 
        I must finish my presentation for the history seminar by 2026-04-20. 
        Also, I have a coding assignment for the AI class due next Friday, 2026-03-27."""
    
    text_input = st.text_area("Or paste your notes here", 
                            value=st.session_state.get("text_input", ""), 
                            height=200)
    
    if st.button("Process Content"):
        content = ""
        filename = "manual_input"
        
        if upload_file:
            # Save temporarily to parse
            with open("temp.pdf", "wb") as f:
                f.write(upload_file.getbuffer())
            content = extract_text_from_pdf("temp.pdf")
            filename = upload_file.name
            os.remove("temp.pdf")
        elif text_input:
            content = text_input
            
        if content:
            with st.spinner("Ingesting and processing..."):
                try:
                    # Ingest
                    resp = requests.post(f"{API_URL}/ingest", params={"text": content, "filename": filename})
                    if resp.status_code == 200:
                        st.success(f"Content ingested! {resp.json().get('chunks')} chunks created.")
                        
                        # Extract Tasks immediately
                        extract_resp = requests.post(f"{API_URL}/extract_tasks")
                        if extract_resp.status_code == 200:
                            tasks_found = extract_resp.json().get('tasks', [])
                            if tasks_found:
                                st.success(f"Successfully extracted {len(tasks_found)} tasks!")
                            else:
                                st.info("No tasks identified in the text. Try adding more specific deadlines!")
                        else:
                            try:
                                error_detail = extract_resp.json().get('detail', extract_resp.text)
                            except:
                                error_detail = extract_resp.text
                            st.warning(f"Task extraction failed: {error_detail}")
                        
                        # New: Generate Document Summary immediately
                        summary_resp = requests.post(f"{API_URL}/summarize", params={"text": content})
                        if summary_resp.status_code == 200:
                            st.session_state["doc_summary"] = summary_resp.json().get("summary")
                        
                        st.session_state["tasks_extracted"] = True
                    else:
                        st.error(f"Failed to ingest content. Server responded with: {resp.status_code} - {resp.text}")
                except Exception as e:
                    st.error(f"Error connecting to API: {e}")
        else:
            st.warning("Please provide a PDF or text.")

with col2:
    st.header("📝 Summary & Insights")
    
    # Gmail Sync Section
    st.subheader("📬 Gmail Assistant")
    if st.button("Sync & Rank Emails"):
        with st.spinner("Fetching and scoring emails..."):
            try:
                gmail_resp = requests.get(f"{API_URL}/sync_gmail", params={"email": st.session_state.user_email})
                if gmail_resp.status_code == 200:
                    data = gmail_resp.json()
                    top_emails = data.get("top_emails", [])
                    
                    if top_emails:
                        st.success(f"Found {len(top_emails)} high-priority emails!")
                        for email in top_emails:
                            with st.container():
                                st.subheader(f"📩 {email['category']} Email")
                                col_score, col_deadline = st.columns(2)
                                with col_score:
                                    st.metric("Priority Score", f"{email['priority_score']:.1f}")
                                with col_deadline:
                                    st.write(f"📅 Deadline: {email['deadline'] or 'N/A'}")
                                
                                st.markdown(f"**Subject:** {email['subject']}")
                                st.info(f"**Summary:** {email['summary']}")
                                if email['priority_score'] > 75:
                                    st.warning("🚀 Auto-added to processing pipeline due to high priority!")
                                st.divider()
                    else:
                        st.info(data.get("message", "No relevant emails found (Score > 60)."))
                else:
                    st.error(f"Gmail sync failed: {gmail_resp.text}")
            except Exception as e:
                st.error(f"Error syncing Gmail: {e}")
    
    st.divider()
    
    # Daily Summary Section
    st.subheader("📅 Daily Overview")
    
    # Show document summary if available
    if st.session_state.get("doc_summary"):
        st.markdown("**Processed Document Summary:**")
        st.info(st.session_state["doc_summary"])
        st.divider()
        
    if st.button("Generate RAG Summary"):
        with st.spinner("Summarizing ingested content..."):
            try:
                resp = requests.post(f"{API_URL}/summarize")
                if resp.status_code == 200:
                    st.write(resp.json().get("summary"))
                else:
                    st.error("Failed to generate summary. Ensure content is ingested.")
            except Exception as e:
                st.error(f"Error: {e}")

st.divider()

st.header("✅ Task Management")
try:
    resp = requests.get(f"{API_URL}/tasks")
    if resp.status_code == 200:
        tasks = resp.json().get("tasks", [])
        
        if tasks:
            ready_tasks = []
            for i, task in enumerate(tasks):
                col_check, col_priority, col_task, col_date = st.columns([0.1, 0.15, 0.45, 0.3])
                with col_check:
                    is_ready = st.checkbox("", key=f"task_{i}")
                with col_priority:
                    priority = task.get("priority", "medium").lower()
                    if priority == "high":
                        st.error("🔴 High")
                    elif priority == "medium":
                        st.warning("🟡 Medium")
                    else:
                        st.info("🟢 Low")
                with col_task:
                    st.write(task.get("task"))
                with col_date:
                    st.write(f"📅 {task.get('deadline')}")
                
                if is_ready:
                    ready_tasks.append(task)
            
            if st.button("Schedule on Google Calendar"):
                if ready_tasks:
                    with st.spinner("Authenticating and scheduling..."):
                        try:
                            resp_ready = requests.post(
                                f"{API_URL}/schedule_event",
                                params={"email": st.session_state.user_email},
                                json={"tasks": ready_tasks}
                            )
                            if resp_ready.status_code == 200:
                                st.success("Events created successfully!")
                                result = resp_ready.json()
                                if "events" in result:
                                    for link in result["events"]:
                                        st.markdown(f"🔗 [View Event on Calendar]({link})")
                            else:
                                st.error(f"Failed to create events: {resp_ready.text}")
                        except Exception as e:
                            st.error(f"Error connecting to backend: {e}")
                else:
                    st.warning("Select tasks to schedule.")
        elif st.session_state.get("tasks_extracted"):
            st.info("No tasks found in the provided text. Try text with dates!")
        else:
            st.info("No tasks extracted yet. Process some content first!")
except Exception as e:
    st.error(f"Error fetching tasks: {e}")
