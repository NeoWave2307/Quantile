from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from .routers import auth_routes, mentor_routes, student_routes
from .services import scoring  # noqa: F401  (loads the model at startup, so a missing file fails early)

app = FastAPI(title="Quantile")
for r in (auth_routes.router, student_routes.router, mentor_routes.router):
    app.include_router(r)

STATIC = Path(__file__).resolve().parent.parent / "static"


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")
