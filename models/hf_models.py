import os
import json
import re
from typing import List, Dict, Any
from dotenv import load_dotenv
from huggingface_hub import InferenceClient

load_dotenv()

class AIModels:
    def __init__(self):
        token = os.getenv("HF_TOKEN")
        # ✅ Using huggingface_hub's InferenceClient is the most robust way to use the API
        self.client = InferenceClient(token=token)
        self.summary_model = "facebook/bart-large-cnn"
        self.extraction_model = "Qwen/Qwen2.5-7B-Instruct"

    def query_api(self, model: str, payload: dict) -> Any:
        """Helper to maintain compatibility with existing code while using InferenceClient."""
        try:
            # We use the generic post method to support any model and payload
            response = self.client.post(
                json=payload,
                model=model,
            )
            # InferenceClient's post returns bytes, so we need to decode and parse JSON
            return json.loads(response.decode("utf-8"))
        except Exception as e:
            return {"error": str(e)}

    # ------------------- SUMMARIZATION -------------------
    def summarize_content(self, text: str) -> str:
        try:
            summary = self.client.summarization(text, model=self.summary_model)
            return summary.summary_text if hasattr(summary, "summary_text") else str(summary)
        except Exception as e:
            return f"Error: {str(e)}"

    # ------------------- TASK EXTRACTION -------------------
    def extract_tasks(self, text: str) -> List[Dict[str, str]]:
        # Using a very clear instruction format for the AI
        prompt = f"""<s>[INST] You are an AI system that extracts actionable tasks from text. 

### Instructions:
Identify ALL tasks (explicit + implicit).
Include deadlines, meetings, reminders.
Convert into clear actions.
If no tasks exist, return [].

### STRICT OUTPUT FORMAT:
Return ONLY a valid JSON array of objects. 
Example format:
[
  {{
    "task": "clear task description",
    "deadline": "YYYY-MM-DD or natural language or null",
    "priority": "high/medium/low"
  }}
]

### Text to process:
{text}
[/INST]"""

        try:
            # Using chat_completion for extraction models like Qwen/Mistral
            messages = [{"role": "user", "content": prompt}]
            response = self.client.chat_completion(
                messages=messages,
                model=self.extraction_model,
                max_tokens=1000,
                temperature=0.1
            )
            
            output = response.choices[0].message.content.strip()
            print(f"\n--- AI EXTRACTION RAW OUTPUT ---\n{output}\n--------------------------------")

            # ✅ Level 1: Try finding JSON block using Regex
            match = re.search(r"\[.*\]", output, re.DOTALL)
            if match:
                json_str = match.group()
                try:
                    tasks = json.loads(json_str)
                    if isinstance(tasks, list): return tasks
                except:
                    pass

            # ✅ Level 2: Try direct JSON parse of the whole output
            try:
                tasks = json.loads(output)
                if isinstance(tasks, list): return tasks
            except:
                pass
        except Exception as e:
            print(f"DEBUG - Extraction Error: {e}")

        return []

    def smart_email_filter(self, email_text: str) -> Dict[str, Any]:
        """Analyzes and ranks emails by importance and urgency."""
        prompt = f"""<s>[INST] You are an AI system that analyzes emails and ranks them by importance and urgency.

TASK:
For the provided email, determine:
1. Importance (0–100)
2. Urgency (0–100)
3. Extract: Deadline (if any), Key intent (meeting, task, info, promotion)

SCORING RULES:
* HIGH IMPORTANCE: Assignments, deadlines, meetings, work updates.
* HIGH URGENCY: Contains dates like "today", "tomorrow", specific deadlines.
* LOW PRIORITY: Promotions, ads, newsletters.

FINAL PRIORITY SCORE calculation: (importance * 0.6) + (urgency * 0.4)

OUTPUT FORMAT (STRICT JSON ONLY):
{{
  "category": "Important / Medium / Low",
  "importance": number,
  "urgency": number,
  "priority_score": number,
  "deadline": "YYYY-MM-DD or null",
  "summary": "short summary"
}}

RULES:
* Be strict and realistic.
* Do NOT mark everything as important.
* Ignore promotions unless extremely relevant.
* Keep summary short.

INPUT:
{email_text}
[/INST]"""
        try:
            messages = [{"role": "user", "content": prompt}]
            response = self.client.chat_completion(
                messages=messages,
                model=self.extraction_model,
                max_tokens=500,
                temperature=0.1
            )
            output = response.choices[0].message.content.strip()
            
            # Extract JSON block
            match = re.search(r"\{.*\}", output, re.DOTALL)
            if match:
                return json.loads(match.group())
        except Exception as e:
            print(f"DEBUG - Email Filter Error: {e}")
        return None

    def get_embeddings(self, text: str):
        pass
