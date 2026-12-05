import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.api.v1.agents import router as agents_router
from app.api.v1.auth import router as auth_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.finance import router as finance_router
from app.api.v1.orders import agent_router, router as orders_router
from app.api.v1.system import router as system_router
from app.core.config import settings
from app.core.errors import AppError
from app.realtime import hub

router = APIRouter()
router.include_router(auth_router)
router.include_router(orders_router)
router.include_router(agent_router)
router.include_router(agents_router)
router.include_router(dashboard_router)
router.include_router(finance_router)
router.include_router(system_router)


def error_body(code: str, message: str, details: dict | None = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details or {}}}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.assert_production_safe()
    upload = Path(settings.upload_dir)
    try:
        upload.mkdir(parents=True, exist_ok=True)
    except OSError:
        fallback = Path("uploads")
        fallback.mkdir(parents=True, exist_ok=True)
        settings.upload_dir = str(fallback.resolve())
    hub.set_loop(asyncio.get_running_loop())
    yield


app = FastAPI(
    title="SwiftDeliver API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router, prefix="/api/v1")


@app.middleware("http")
async def private_cache(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    return response


@app.exception_handler(AppError)
async def app_error(_request: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message, exc.details))


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError):
    details = []
    for item in exc.errors():
        details.append({"loc": [str(part) for part in item.get("loc", [])], "msg": item.get("msg", "")})
    return JSONResponse(status_code=422, content=error_body("VALIDATION_ERROR", "Check the submitted fields", {"errors": details}))


@app.exception_handler(IntegrityError)
async def integrity_error(_request: Request, _exc: IntegrityError):
    return JSONResponse(status_code=409, content=error_body("CONFLICT", "This record already exists"))
