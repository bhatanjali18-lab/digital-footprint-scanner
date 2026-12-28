# Digital Footprint Scanner (Flask)

Log in, connect one or more Gmail accounts (Google OAuth 2.0, read-only), scan for verification / welcome
emails, and see every website you registered on, with category, risk, a Digital Footprint Score and a dashboard.

**Privacy:** only website name, category, which Gmail, first-seen date and risk are saved.
Email subject and body are never requested and never stored. Only the `From` and `Date` headers are read.

## 1. Run (demo mode, no Google needed)
Open a terminal INSIDE this folder (the one that contains app.py), then:
```
python -m venv venv
venv\Scripts\activate          # Windows   (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env         # Mac/Linux: cp .env.example .env
python app.py
```
Open http://localhost:5000 , register, then press **Use demo data**.

## 2. Real Gmail scanning (Google setup)
1. Go to https://console.cloud.google.com and create a project.
2. APIs & Services, Library: enable **Gmail API**.
3. OAuth consent screen: User type **External**. Add the scope `.../auth/gmail.readonly`.
   Under **Test users** add every Gmail you want to scan (your own Gmails).
4. Credentials, Create credentials, **OAuth client ID**, type **Web application**.
   Authorized redirect URI: `http://localhost:5000/oauth2callback`
5. Download the JSON and save it in this folder as `client_secret.json`.
6. Run `python check_setup.py`. It must say "All good".
7. Run `python app.py`, press **Connect a Gmail**, accept the Google screen, then **Scan now**.
   Repeat "Connect a Gmail" for each extra Gmail.

While the Google app is in "Testing" mode, only listed test users can connect, and Google shows an
"unverified app" warning (click Advanced, then Continue). That is normal for a student project.
`gmail.readonly` is a restricted scope: a public release needs Google's security verification.

## How the authorization works
1. **Connect** sends the user to Google with `access_type=offline` and PKCE. A random `state` is kept in the session.
2. Google returns to `/oauth2callback`. We check the `state`, exchange the code for tokens and read the Gmail address.
3. The **refresh token is encrypted (Fernet)** before it is saved. Short-lived access tokens are never stored.
4. **Scan** decrypts the token, Google gives a fresh access token, and we fetch only `From` + `Date`.
5. If the user revokes access, the scan detects it and the Gmail shows **Reconnect**.
6. **Remove Gmail** deletes its data and also revokes the token at Google.
7. All forms use CSRF tokens; passwords are hashed.

## MySQL (optional)
Create database `footprint`, then in `.env`:
`DATABASE_URL=mysql+pymysql://user:password@localhost/footprint`

## Tests
`python -m unittest tests.test_app` (17 tests, Google calls are mocked)

## Folder structure
```
app.py  config.py  models.py  check_setup.py
routes/    auth.py  gmail.py  dashboard.py
services/  extractor.py  categorizer.py  scorer.py  scanner.py  crypto.py
templates/ static/ tests/
```

## Score
Start 100. Subtract 1 per account, 4 per finance, 2 per social, 2 per shopping, 2 per account older than
2 years, 3 per website found in 2+ Gmails. 80-100 Low, 50-79 Medium, 0-49 High.

## Before real use
Set a long random `SECRET_KEY` and an `ENCRYPTION_KEY` in `.env`, and use HTTPS.
Changing `ENCRYPTION_KEY` later makes old tokens unreadable (users just reconnect).
