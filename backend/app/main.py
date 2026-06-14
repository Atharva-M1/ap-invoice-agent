from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.invoices import router as invoices_router
from app.api.metrics import router as metrics_router
from app.core.exceptions import APInvoiceError, NotFoundError
from app.core.logging import configure_logging

configure_logging()

app = FastAPI(title="AP Invoice Agent", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(NotFoundError)
async def not_found_handler(_: Request, exc: NotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc), "code": "not_found"})


@app.exception_handler(APInvoiceError)
async def app_error_handler(_: Request, exc: APInvoiceError):
    return JSONResponse(status_code=400, content={"detail": str(exc), "code": "app_error"})


@app.get("/")
async def root() -> dict[str, str]:
    return {"status": "ok", "service": "ap-invoice-agent"}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "healthy"}


API_PREFIX = "/api/v1"
app.include_router(invoices_router, prefix=API_PREFIX)
app.include_router(metrics_router, prefix=API_PREFIX)
