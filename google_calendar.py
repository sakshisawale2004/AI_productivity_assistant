import datetime
import os.path
import json
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

# If modifying these SCOPES, delete the file token.json.
SCOPES = [
    'https://www.googleapis.com/auth/calendar',
    'https://www.googleapis.com/auth/gmail.readonly'
]

def authenticate_google_creds():
    creds = None
    if os.path.exists('token.json'):
        try:
            creds = Credentials.from_authorized_user_file('token.json', SCOPES)
        except Exception as e:
            print(f"Error loading token.json: {e}")
            creds = None

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as e:
                print(f"Error refreshing credentials: {e}")
                creds = None
        
        if not creds:
            if not os.path.exists('credentials.json'):
                raise FileNotFoundError("credentials.json not found. Please download it from Google Cloud Console.")
            
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
            
        with open('token.json', 'w') as token:
            token.write(creds.to_json())
    return creds

def authenticate_google():
    try:
        creds = authenticate_google_creds()
        service = build('calendar', 'v3', credentials=creds)
        return service
    except Exception as e:
        print(f"Error building calendar service: {e}")
        return None

def get_gmail_service():
    try:
        creds = authenticate_google_creds()
        service = build('gmail', 'v1', credentials=creds)
        return service
    except Exception as e:
        print(f"Error building gmail service: {e}")
        return None

def fetch_emails(service, max_results=20):
    try:
        # Removed unread filter 'q="is:unread"' to fetch more emails
        results = service.users().messages().list(userId='me', maxResults=max_results).execute()
        messages = results.get('messages', [])
        
        emails = []
        for msg in messages:
            msg_data = service.users().messages().get(userId='me', id=msg['id']).execute()
            snippet = msg_data.get('snippet', '')
            subject = ""
            for header in msg_data['payload']['headers']:
                if header['name'] == 'Subject':
                    subject = header['value']
                    break
            emails.append({"subject": subject, "snippet": snippet, "body": snippet}) # Body is same as snippet for serverless speed
        return emails
    except Exception as e:
        print(f"Error fetching emails: {e}")
        return []

def create_event(service, event_data):
    try:
        event = service.events().insert(
            calendarId='primary',
            body=event_data
        ).execute()
        return event.get('htmlLink')
    except Exception as e:
        print(f"Error creating event: {e}")
        return None
