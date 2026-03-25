import streamlit as st
import requests
import json
import os
from utils.pdf_parser import extract_text_from_pdf

# Changed to 8002 to avoid persistent "Port in use" conflicts
API_URL = "http://localhost:8002"

st.set_page_config(page_title="AI Productivity Assistant", layout="wide")

st.title("🚀 AI Productivity Assistant")
st.markdown("Automate your workflows: Summarize, Extract Tasks, and Schedule!")

# Sidebar for configuration
with st.sidebar:
    st.header("Settings")
    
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
                        st.session_state["tasks_extracted"] = True
                    else:
                        st.error(f"Failed to ingest content. Server responded with: {resp.status_code} - {resp.text}")
                except Exception as e:
                    st.error(f"Error connecting to API: {e}")
        else:
            st.warning("Please provide a PDF or text.")

with col2:
    st.header("📝 Summary & Insights")
    if st.button("Generate Daily Summary"):
        with st.spinner("Summarizing..."):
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
