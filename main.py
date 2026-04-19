import uvicorn
import os

# Simple entrypoint to run the FastAPI app with the default port 5000.
# Use: python main.py
if __name__ == "__main__":
    # `reload=True` spawns a separate reloader process (and can leave multiple `main.py`
    # processes running if started repeatedly). Default to no reload; enable via env.
    reload = os.getenv("UVICORN_RELOAD", "0") == "1"
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=5000,
        reload=reload,
    )
