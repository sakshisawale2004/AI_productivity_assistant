# AI Productivity Assistant

An AI-powered assistant built for hackathons to automate workflows for students and professionals.

## Features
1. **Content Ingestion**: Upload PDFs or paste text notes.
2. **RAG Knowledge Base**: Uses FAISS and MiniLM embeddings for context-aware retrieval.
3. **Daily Summary**: Summarizes documents using Qwen2.5-7B-Instruct.
4. **Smart Task Extraction**: Extracts tasks and deadlines as JSON using NuExtract-tiny.
5. **Persistence**: Saves tasks and metadata to MongoDB.
6. **Calendar Prep**: Prepares extracted tasks for Google Calendar integration.

## Tech Stack
- **Frontend**: Streamlit
- **Backend**: FastAPI / LangChain
- **AI Models**: Hugging Face Inference API
- **Vector DB**: FAISS
- **Database**: MongoDB

## Setup

1. **Clone the repository** (or use the files in this directory).
2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
3. **Configure Environment Variables**:
   Update the `.env` file with your `HF_TOKEN` and `MONGO_URI`.
4. **Start MongoDB**: Ensure MongoDB is running locally or provide a remote URI.
5. **Run the Backend**:
   ```bash
   python -m api.main
   ```
6. **Run the Frontend**:
   ```bash
   streamlit run app.py
   ```

## API Endpoints
- `POST /ingest`: Process PDF/text content.
- `POST /summarize`: Generate a summary of ingested content.
- `POST /extract_tasks`: Extract tasks and deadlines.
- `GET /tasks`: Retrieve saved tasks.
- `POST /schedule_ready`: Prepare tasks for calendar.
