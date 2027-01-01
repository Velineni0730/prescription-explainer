# Prescription Explainer
Research prototype, not a medical device and not medical advice.

    backend/    Python server (Render)     backend/.env   API key, access code, model list
    frontend/   web pages (Vercel)         frontend/.env  backend address

## Try on your PC first
Put your key in `backend/.env`, then run `start.bat` (or `cd backend && python3 app.py`).
Open http://127.0.0.1:8000. Leave ALLOWED_ORIGINS and APP_ACCESS_CODE empty for local use.

## Put it online
Push this folder to a **private** GitHub repo. `.env` files are git-ignored, so type the values into each dashboard.

**1. Render (backend)**: New > Web Service > your repo
- Root directory `backend`, Runtime Python
- Build command `pip install -r requirements.txt`, Start command `python app.py`
- Environment: `GEMINI_API_KEY`, `APP_ACCESS_CODE`, `GEMINI_MODELS`

**2. Vercel (frontend)**: Add New > Project > same repo
- Root directory `frontend`
- Environment: `BACKEND_URL` = your Render address

**3. Back in Render** add `ALLOWED_ORIGINS` = your Vercel address (no slash at the end) and redeploy.

A free Render service sleeps after 15 idle minutes and takes about a minute to wake.
Anyone who has the access code can use your quota, so share it only with your guide.

## Models and quota
On a quota, missing-model or server error the next model in `GEMINI_MODELS` is tried.
Google applies limits per project and per model; more keys in one project add nothing.
"Compare all 3" and the batch page keep one model for all three methods, and redo a case if it runs out.
Check the names and your limits in Google AI Studio; remove any model you do not have.

## Batch testing (batch.html)
Add images > black out personal details > read > correct the text > type the right answers > mark ready
> run > show scores > download CSV. Cases live in your browser: **download a backup** after each session.
Use one browser and one address (local or online); each keeps its own cases.

## Tests
`cd backend && python -m unittest discover tests`

## Limits
Small unreviewed drug list; handwriting can be misread; no user accounts; chrF++ is not shown on the batch page.
Google's Gemini API terms restrict medical-advice and clinical use and ask that no personal data go to the free tier.
