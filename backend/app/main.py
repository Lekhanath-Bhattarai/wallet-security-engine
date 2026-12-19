
from fastapi import FastAPI

app = FastAPI(
    title="Wallet Security Engine",
    description="Simulated digital wallet and transaction security API",
    version="0.1.0",
)


@app.get("/health")
def health_check():
    return {"status": "ok"}
