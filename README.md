# Saakshi Studio

Saakshi is a standalone proof-of-work agent for Incursion 2027 Round 2, RP-4. A candidate consents to a synthetic work session. A separate Python process runs actual CSV jobs against local files and signs its observations. Saakshi checks the recorded workflow against these observations, routes uncertain evidence to a reviewer, and challenges eligible candidates to repair a CSV workflow. Employers receive a pseudonymous card with a plain-language explanation of its evidence and limits.

[Product requirements](PRD.md) · [Agent architecture](AGENT_ARCHITECTURE.md) · [Round 2 demo](ROUND2.md) · [Evaluation](EVALUATION.md) · [UI master prompt](UI_MASTER_PROMPT.md) · [Deployment](DEPLOYMENT.md)

## Clone and run with Docker

```sh
git clone https://github.com/UniqCoder/Incursion.git
cd Incursion
docker compose up --build -d
```

Open [the landing page](http://127.0.0.1:8000/) and choose **Try the live demo**. The app generates its local database and signing keys on first start.

## Turn on Gemini

Gemini explains each decision in English, Hindi or Marathi. It sees only redacted, synthetic session metadata and never decides a result or awards a skill.

1. Create a key in [Google AI Studio](https://aistudio.google.com/apikey).
2. Copy `.env.example` to `.env` and put the key after `GEMINI_API_KEY=`. Git ignores `.env`.
3. Restart the app. The agent console should show **GEMINI** as the provider.

If Gemini is unreachable or a reply fails the safety check, the app shows its built-in text. Everything else works without a key.

## Run locally on Windows

With Python 3.10+ and Node.js 20.19+ installed, run these from the project directory in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci
npm.cmd run build
.\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open [the Saakshi landing page](http://127.0.0.1:8000/) in Chrome or Edge, then choose **Try the live demo**. For frontend development, keep FastAPI running and use `npm.cmd run dev` in another terminal. Vite forwards API calls to port 8000. For a container build, run `docker compose up --build -d`.

## Try the three personas

1. **Genuine worker.** Consent and replay. Run the faulty mapping once, then choose `incoming/sales.csv` and set the other options to match the brief on screen. The brief changes every session and you have three attempts. All six hidden cases should pass. Issue the card. Open verification, then try **Verify an edited copy**.
2. **Padded profile.** Start a new session. Replay the padded profile and review the idle interval. Choose **Exclude idle time and test skill**, pass the repair, and issue a card with the review outcome.
3. **Scripted fake.** Start a new session and replay the scripted fixture. Inspect the contradiction between the trace and the simulated runner, record insufficient evidence, and issue a signed assessment with no skill award.

For the disclosure demo, open **Reveal identity to one employer** on an issued card. Select the fields, create an invitation, and open it in an employer tab. Enter the separately displayed access code. The ordinary public verification page carries neither field.

The demo stores sessions and local signing keys in `.saakshi/`. Set `SAAKSHI_DATA` to a different directory for an isolated run. The runner is spawned automatically with the same Python interpreter and requires no external service. Run `python -m unittest discover -s tests` for the tests and `python -m server.evaluation` to execute the fresh local-runner fixture set. Local links and QR codes point to the current server. A localhost URL is reachable only from the same computer.
