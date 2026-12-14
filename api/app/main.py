from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import jobs, models  # noqa: F401  (models registers tables)
from .config import get_settings
from .db import Base, engine
from .routers import (
    admin,
    assignments,
    auth,
    books,
    coach,
    community,
    courses,
    digest,
    essays,
    exams,
    groups,
    learn,
    me,
    progress,
    reports,
    review,
    teacher,
    tickets,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)  # base build; add Alembic migrations before launch
    jobs.resume_interrupted()
    yield


app = FastAPI(title="Nouramooz API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[get_settings().web_base_url, "http://localhost:3000"],
                   allow_methods=["*"], allow_headers=["*"])
for r in (auth.router, books.router, courses.router, exams.router, review.router, digest.router, tickets.router, assignments.router, learn.router, community.router, groups.router, coach.router, me.router, progress.router, essays.router, reports.router, teacher.router,
          admin.router):
    app.include_router(r)


@app.get("/health")
def health():
    return {"ok": True}
