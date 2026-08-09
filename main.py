"""AEGIS-AI Root Application Entrypoint for Cloud & Railway Deployments."""
import os
import uvicorn
from backend.main import app as _app

app = _app

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    print(f"AEGIS-AI server launching on host 0.0.0.0, port {port}...")
    uvicorn.run(_app, host="0.0.0.0", port=port)
