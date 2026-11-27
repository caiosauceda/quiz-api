"""Ponto de entrada da aplicação FastAPI."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.routes import jogo, opcoes, salas
from app.schemas.erros import AppException, ErroResponse
from app.store.sala_store import sala_store

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)


async def _limpeza_salas_expiradas():
    while True:
        try:
            sala_store.limpar_expiradas()
        except Exception:
            # Evita que falha inesperada na limpeza encerre a task de background.
            logger.exception("falha_limpeza_salas_expiradas")
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(_limpeza_salas_expiradas())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="Quiz API",
    description="API do jogo de quiz em turnos (v1).",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.app_debug else None,
    redoc_url="/redoc" if settings.app_debug else None,
    openapi_url="/openapi.json" if settings.app_debug else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Infra"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.exception_handler(AppException)
async def app_exception_handler(_: Request, exc: AppException) -> JSONResponse:
    content = ErroResponse(code=exc.code, message=exc.message).model_dump()
    if exc.data:
        content.update(exc.data)
    return JSONResponse(status_code=exc.status_code, content=content)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = ".".join(str(part) for part in first.get("loc", []) if part != "body")
    msg = first.get("msg", "Requisição inválida")
    message = f"{loc}: {msg}" if loc else msg
    return JSONResponse(
        status_code=422,
        content=ErroResponse(code="VALIDACAO_INVALIDA", message=message).model_dump(),
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else "Erro na requisição"
    return JSONResponse(
        status_code=exc.status_code,
        content=ErroResponse(code="ERRO_HTTP", message=detail).model_dump(),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.error("erro_interno_inesperado", exc_info=exc)
    return JSONResponse(
        status_code=500,
        content=ErroResponse(code="ERRO_INTERNO", message="Erro interno inesperado").model_dump(),
    )


app.include_router(opcoes.router)
app.include_router(salas.router)
app.include_router(jogo.router)
