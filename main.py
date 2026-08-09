"""AEGIS-AI Root Application Entrypoint for Railpack / Railway."""
import os
import uvicorn
from backend.main import app as _app

app = _app

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
