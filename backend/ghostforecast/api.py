from fastapi import FastAPI

app = FastAPI(title="GhostForecast")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
