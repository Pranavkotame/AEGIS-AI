"""AEGIS-AI Root Application Entrypoint for Railpack / Railway (main.py)."""
import os
import uvicorn
from backend.main import app as _app

app = _app

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run(_app, host="0.0.0.0", port=port)
