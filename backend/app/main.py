from __future__ import annotations

from pathlib import Path
from typing import List

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .benchmark_manager import BenchmarkManager
from .models import (
    BenchmarkListItem,
    BenchmarkRequest,
    BenchmarkResult,
    LLMServiceConfig,
    PromptPreviewRequest,
    PromptPreviewResponse,
)
from .service_store import ServiceStore
from .utils import generate_prompt, render_template


BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR.parent / "frontend"
INDEX_FILE = FRONTEND_DIR / "index.html"

app = FastAPI(title="LLM Benchmark Dashboard API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

service_store = ServiceStore()
benchmark_manager = BenchmarkManager(service_store)


@app.get("/api/services", response_model=List[LLMServiceConfig])
async def list_services() -> List[LLMServiceConfig]:
    return service_store.list_services()


@app.post("/api/services", response_model=LLMServiceConfig)
async def create_service(service: LLMServiceConfig) -> LLMServiceConfig:
    return service_store.upsert_service(service)


@app.delete("/api/services/{service_id}")
async def delete_service(service_id: str) -> None:
    if not service_store.get_service(service_id):
        raise HTTPException(status_code=404, detail="Service not found")
    service_store.delete_service(service_id)


@app.get("/api/benchmarks", response_model=List[BenchmarkListItem])
async def list_benchmarks() -> List[BenchmarkListItem]:
    return benchmark_manager.list_benchmarks()


@app.post("/api/benchmarks", response_model=BenchmarkResult, status_code=201)
async def create_benchmark(request: BenchmarkRequest) -> BenchmarkResult:
    if not request.service_ids:
        raise HTTPException(status_code=400, detail="At least one service must be selected")
    return await benchmark_manager.create_benchmark(request)


@app.get("/api/benchmarks/{benchmark_id}", response_model=BenchmarkResult)
async def get_benchmark(benchmark_id: str) -> BenchmarkResult:
    benchmark = benchmark_manager.get_benchmark(benchmark_id)
    if not benchmark:
        raise HTTPException(status_code=404, detail="Benchmark not found")
    return benchmark


@app.post("/api/prompts/preview", response_model=PromptPreviewResponse)
async def preview_prompt(request: PromptPreviewRequest) -> PromptPreviewResponse:
    prompt = generate_prompt(
        token_target=request.prompt_tokens,
        template=render_template(request.prompt_template, {"payload": "example payload"}),
    )
    return PromptPreviewResponse(preview=prompt)


if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/{full_path:path}")
async def serve_frontend(full_path: str):
    if INDEX_FILE.exists():
        return FileResponse(INDEX_FILE)
    raise HTTPException(status_code=404, detail="Frontend not built")
