"""Run:  python check_setup.py
Checks your Google OAuth setup before you start the app."""
import json
import os

from config import Config


def main():
    ok = True
    path = Config.GOOGLE_CLIENT_SECRETS_FILE
    print(f"Looking for {path} ...")
    if not os.path.exists(path):
        print("  X  File not found. Download the OAuth client JSON from Google Cloud Console")
        print("     (Credentials -> your Web client -> Download JSON) and save it with this name.")
        return
    try:
        with open(path) as f:
            data = json.load(f)
    except Exception as e:
        print(f"  X  Not valid JSON: {e}")
        return
    info = data.get("web")
    if not info:
        print("  X  This looks like a Desktop client. Create a *Web application* client instead.")
        ok = False
    else:
        print("  OK Web client found.")
        uris = info.get("redirect_uris", [])
        want = Config.GOOGLE_REDIRECT_URI
        if want in uris:
            print(f"  OK Redirect URI registered: {want}")
        else:
            print(f"  X  Redirect URI {want} is NOT in the client. Registered: {uris}")
            print("     Add it under 'Authorized redirect URIs' in Google Cloud Console.")
            ok = False
    if Config.SECRET_KEY == "dev-secret-change-me":
        print("  !  SECRET_KEY is the default. Set a long random value in .env.")
    print("\nAll good. Run: python app.py" if ok else "\nFix the items marked X, then run this again.")


if __name__ == "__main__":
    main()
