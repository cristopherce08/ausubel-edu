from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.academics.routes import router as academic_router
from app.curriculum.retrieval import router as retrieval_router
from app.curriculum.routes import router as library_router
from app.planning.routes import router as planning_router
from app.auth.routes import router as auth_router
from app.platform.automation_routes import admin_automation_router, automation_router
from app.platform.health import router as health_router
from app.research.analysis.routes import router as research_analysis
from app.research.catalog import router as research_catalog
from app.research.applications import router as research_applications
from app.research.reports import router as research_reports
from app.study.reflection import router as reflection_router
from app.study.teaching import router as teaching_router
from app.study.program import router as program_router
from app.study.routes import router as study_router
from app.tutor.routes import router as tutor_router


app = FastAPI(
    title="Ausubel Edu API",
    description="Gestión académica, tutoría curricular local, autorreflexión y seguimiento docente.",
    version="0.6.0",
    openapi_url="/api/openapi.json",
    docs_url=None,
    redoc_url=None,
)


@app.middleware("http")
async def prevent_api_caching(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": "Revisa el formato de los datos enviados"})


app.include_router(auth_router, prefix="/api")
app.include_router(health_router, prefix="/api")
app.include_router(automation_router, prefix="/api")
app.include_router(admin_automation_router, prefix="/api")

app.include_router(academic_router, prefix="/api")
app.include_router(planning_router, prefix="/api")
app.include_router(library_router, prefix="/api")
app.include_router(retrieval_router, prefix="/api")

app.include_router(study_router, prefix="/api")
app.include_router(tutor_router, prefix="/api")

app.include_router(reflection_router, prefix="/api")
app.include_router(teaching_router, prefix="/api")
app.include_router(program_router, prefix="/api")

app.include_router(research_catalog, prefix="/api")
app.include_router(research_applications, prefix="/api")
app.include_router(research_reports, prefix="/api")

app.include_router(research_analysis, prefix="/api")
