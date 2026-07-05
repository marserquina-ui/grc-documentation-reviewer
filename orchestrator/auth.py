import os
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

# Full drive scope for now — read the inbox, write the reviewed copy.
# Can be tightened to least-privilege later.
SCOPES = ["https://www.googleapis.com/auth/drive"]

def get_service():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as f:
            f.write(creds.to_json())
    return build("drive", "v3", credentials=creds)

if __name__ == "__main__":
    service = get_service()
    results = service.files().list(pageSize=5, fields="files(id, name)").execute()
    for f in results.get("files", []):
        print(f["name"], "→", f["id"])
