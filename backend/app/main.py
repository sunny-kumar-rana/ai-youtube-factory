from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes.approvals import router as approvals_router
from app.api.routes.assets import router as assets_router
from app.api.routes.episodes import router as episodes_router
from app.api.routes.media_jobs import router as media_jobs_router
from app.api.routes.production_tasks import router as production_tasks_router
from app.api.routes.projects import router as projects_router
from app.api.routes.research_sources import router as research_sources_router
from app.api.routes.scripts import router as scripts_router
from app.api.routes.topics import router as topics_router
from app.db.session import engine

app = FastAPI(
    title="AI YouTube Factory API",
    version="0.1.0",
    description="Production management API for AI YouTube Factory.",
)


app.include_router(projects_router, prefix="/api/v1")
app.include_router(episodes_router, prefix="/api/v1")
app.include_router(research_sources_router, prefix="/api/v1")
app.include_router(scripts_router, prefix="/api/v1")
app.include_router(assets_router, prefix="/api/v1")
app.include_router(approvals_router, prefix="/api/v1")
app.include_router(production_tasks_router, prefix="/api/v1")
app.include_router(media_jobs_router, prefix="/api/v1")
app.include_router(topics_router, prefix="/api/v1")


@app.get("/")
def root():
    return {
        "message": "AI YouTube Factory API",
        "version": "0.1.0",
    }


@app.get("/health")
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
        }

    except SQLAlchemyError:
        return {
            "status": "unhealthy",
            "database": "disconnected",
        }
