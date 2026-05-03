# Vercel Deployment Pipeline

This project deploys to Vercel as a Python serverless app. The browser UI is in `web/`, and the deployed API entrypoint is `api/index.py`, which imports the shared FastAPI app from `app/asgi.py`.

## Local development

Run the existing local server:

```powershell
python scripts/run_frontend.py
```

Open:

```text
http://127.0.0.1:8765
```

Run tests before pushing:

```powershell
python -m unittest discover -s tests
```

## GitHub workflow

Create a project-local repo if this folder is not already its own repository:

```powershell
git init
git add .
git commit -m "Prepare Vercel deployment"
git branch -M main
git remote add origin https://github.com/<your-user>/<your-repo>.git
git push -u origin main
```

For later changes:

```powershell
git status --short
git add <changed-files>
git commit -m "<clear change summary>"
git push
```

## Vercel setup

1. Go to Vercel and import the GitHub repository.
2. Leave the framework preset as `Other`.
3. Keep the root directory at the repository root.
4. Add environment variables:

```text
ALPHA_VANTAGE_API_KEY=<optional>
OPENAI_API_KEY=<optional>
OPENAI_CHAT_MODEL=gpt-5-mini
```

Do not set `DATA_CACHE_DIR` on Vercel unless you need to override it. When `VERCEL=1`, the app uses `/tmp/transparent-dcf-ai` automatically for ephemeral cache and chat state.

## Deployments

Every push to `main` creates a production deployment if the Vercel project is configured that way. Pull requests create preview deployments.

After each deploy, smoke test:

```text
/
/api/workspace
/api/valuation?provider=sample&ticker=SAMPLE
```

Then test the UI flow with a prompt such as:

```text
Value Apple
```

## Important limitation

Vercel functions are stateless. The current chat workspace stores state in an ephemeral file cache, so chats may reset across deployments or cold starts. That is acceptable for a demo, but production should move workspace state into durable storage such as Vercel KV, Postgres, Supabase, or Redis.
