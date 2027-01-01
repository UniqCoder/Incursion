# Deploy Saakshi

Saakshi ships as one web service for a standalone synthetic-data demo. FastAPI serves the compiled frontend, reads and writes SQLite, and launches the fixed-operation CSV runner as a local child process. It needs no external datasets. Gemini writes the explanations when an API key is set. Without one, every feature still works with built-in text.

## Start the container

From the repository root with a running Docker engine and Compose:

```powershell
docker compose up --build -d
docker compose ps
```

Open [the landing page](http://127.0.0.1:8000/) and [the readiness endpoint](http://127.0.0.1:8000/api/health). The default port uses loopback. If needed, set `SAAKSHI_PORT` before starting Compose.

The container runs as a non-root user with a read-only root filesystem. Compose mounts persistent state at `/var/lib/saakshi` and scratch space at `/tmp`. Persist the entire state volume so the database and runner signing key survive replacement. Back up the volume with the service stopped, or use a coordinated SQLite backup plus the runner key. Restoring only the database leaves previously issued execution receipts without their original trust key.

To turn on Gemini, copy `.env.example` to `.env`, set `GEMINI_API_KEY` and run `docker compose up -d` again. The file is passed to the container at start and is never copied into the image.

Local Ollama is an offline alternative: set `SAAKSHI_LLM_PROVIDER=ollama` and fill in the Ollama lines. Inside a container `127.0.0.1` means the container itself, so it needs one more setting:

- **Linux:** add `COMPOSE_FILE=compose.yaml:compose.ollama.yaml` to `.env`. The container then shares the host network and reaches Ollama on loopback, without exposing Ollama to other machines. The app still binds to loopback by default.
- **Docker Desktop on Windows or macOS:** set `OLLAMA_HOST=http://host.docker.internal:11434` instead. This route has not been tested.

Check `/api/agent/status` to see the configured provider. If the model cannot be reached, the app shows its built-in text and marks the reply as a fallback.

## Publish a judge demo

Run one replica with persistent storage and terminate HTTPS at a reverse proxy or container host. Set `SAAKSHI_ORIGIN` to the exact external origin, such as `https://saakshi.example.org`. Forward the original host and scheme. If using forwarded client addresses to apply per-client limits, set `FORWARDED_ALLOW_IPS` to the trusted proxy address or network. Use WebCrypto-compatible browsers. The local runner still executes inside the same container.

The supplied service binds to loopback on the host by default so a same-host proxy can reach it. Set `SAAKSHI_BIND` only if your hosting topology needs a different bind address. Generated links and QR codes use the visible browser origin. The API checks same-origin mutations and bounds per-client write volume. The app generates its comparison benchmark at startup rather than launching jobs for every page view.

### Example: Railway

The app needs one long-running container and a disk that survives restarts, which rules out static and serverless hosts. Railway builds the included `Dockerfile`. These settings follow its documentation and have not been tested on a live Railway project.

1. Create a service from this repository and keep it at one replica.
2. Attach a volume at `/var/lib/saakshi`. Without it, every restart replaces the signing keys and issued cards stop working.
3. Generate a public domain that targets port `8000`, and set the health check path to `/api/health`.
4. Add these variables, then redeploy:

| Variable | Value |
| --- | --- |
| `SAAKSHI_ORIGIN` | The exact public address, such as `https://example.up.railway.app`, with no trailing slash |
| `GEMINI_API_KEY` | Your key, stored as a secret in the host's settings and never in the repository |
| `SAAKSHI_LLM_PROVIDER` | `gemini` |
| `SAAKSHI_AI_HOURLY_LIMIT` | Calls allowed per hour across all visitors. Choose it from the limits shown in Google AI Studio |
| `FORWARDED_ALLOW_IPS` | `*`, only because the host's proxy is the sole route to the container. Without it, all visitors share one rate limit |
| `PORT` | `8000` |
| `RAILWAY_RUN_UID` | `0`, which Railway documents for images that run as a non-root user and write to a volume |

Turn off sleeping while judges may visit. A sleeping service can fail or delay the first request.

Use the public demo for synthetic sessions only. The local issuer, witness, judge and runner are part of the same deployment. A hosted pilot with real candidate records needs authenticated reviewer and employer accounts and an independently administered evidence source.

## Release smoke check

- Load the landing page and open the genuine session. Accept consent, capture evidence, repair the mapping, and issue a card.
- Open the issued HTTPS card in a separate browser session. Check the claimed skill and the signed execution and judge receipts. Open the edited example and confirm signature rejection.
- Revisit the issued card after recreating the container with the same volume. Confirm revocation and one-time private disclosure with synthetic identity fields.
- Check that **Metrics** displays measured fixture counts and both remaining local-runner misses.

[Docker multi-stage builds](https://docs.docker.com/build/building/multi-stage/) · [Docker Compose environment variables](https://docs.docker.com/compose/how-tos/environment-variables/set-environment-variables/)
