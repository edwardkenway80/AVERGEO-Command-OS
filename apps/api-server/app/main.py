from fastapi import FastAPI

app = FastAPI(
    title="AVERGEO Command OS",
    version="0.1.0",
    description="Private Business & Intelligence Operating System",
)


@app.get("/api/v1/health", tags=["system"])
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "avergeo-command-os-api",
        "version": "0.1.0",
    }
