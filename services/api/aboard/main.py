"""FastAPI app for the Aboard daemon."""
from fastapi import FastAPI

from aboard import __version__
from aboard.channels import CHANNELS
from aboard.providers import KNOWN_PROVIDERS
from aboard.scheduler import DEFAULT_JOBS

app = FastAPI(title="Aboard Agent", version=__version__)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/api/overview")
def overview() -> dict:
    """Dashboard overview payload (skeleton data until connectors land)."""
    return {
        "providers": list(KNOWN_PROVIDERS),
        "channels": CHANNELS,
        "jobs": [job.__dict__ for job in DEFAULT_JOBS],
        "widgets": ["calendar", "timetable", "tasks", "social-stats", "latest-updates"],
    }
