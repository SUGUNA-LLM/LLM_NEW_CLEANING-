import uvicorn

# Simple entrypoint to run the FastAPI app with the default port 5000.
# Use: python main.py
if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=5000,
        reload=True,
    )
