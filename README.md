# Document Engine (Python, V2)

FastAPI microservice for AI document generation and rendering.

## Run locally

```
cd doc_engine
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

## Health check

```
curl http://localhost:8000/health
```
