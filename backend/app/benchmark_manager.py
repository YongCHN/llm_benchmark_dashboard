from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import math

import httpx

from .models import (
    BenchmarkListItem,
    BenchmarkRequest,
    BenchmarkResult,
    BenchmarkStatus,
    BenchmarkWorkload,
    LLMServiceConfig,
    ServiceMetric,
)
from .service_store import ServiceStore
from .utils import approximate_tokens, generate_prompt, random_payload, render_template


class ServiceRunResult:
    def __init__(self, service: LLMServiceConfig, workload: BenchmarkWorkload) -> None:
        self.service = service
        self.workload = workload
        self.latencies_ms: List[float] = []
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0
        self.prefill_ms = 0.0
        self.decode_ms = 0.0
        self.successful = 0
        self.failed = 0
        self.start_time: Optional[float] = None
        self.end_time: Optional[float] = None

    def record(
        self,
        latency_ms: float,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        prefill_ms: Optional[float],
        decode_ms: Optional[float],
        success: bool,
    ) -> None:
        if self.start_time is None:
            self.start_time = time.perf_counter()
        self.latencies_ms.append(latency_ms)
        self.prompt_tokens += prompt_tokens
        self.completion_tokens += completion_tokens
        self.total_tokens += total_tokens
        if prefill_ms is not None:
            self.prefill_ms += prefill_ms
        if decode_ms is not None:
            self.decode_ms += decode_ms
        if success:
            self.successful += 1
        else:
            self.failed += 1
        self.end_time = time.perf_counter()

    def to_service_metric(self) -> ServiceMetric:
        if not self.latencies_ms:
            return ServiceMetric(
                service_id=self.service.id,
                service_name=self.service.name,
                total_requests=0,
                successful_requests=0,
                failed_requests=0,
                avg_latency_ms=0.0,
                p95_latency_ms=0.0,
                throughput_rps=0.0,
                tpot_ms_per_token=None,
                decoding_tps=None,
                prefill_tps=None,
                total_tokens=0,
                prompt_tokens=0,
                completion_tokens=0,
            )

        avg_latency = sum(self.latencies_ms) / len(self.latencies_ms)
        if len(self.latencies_ms) > 1:
            sorted_latencies = sorted(self.latencies_ms)
            p95_index = min(len(sorted_latencies) - 1, math.ceil(0.95 * len(sorted_latencies)) - 1)
            p95_latency = sorted_latencies[p95_index]
        else:
            p95_latency = avg_latency
        total_duration = max(0.001, (self.end_time or time.perf_counter()) - (self.start_time or time.perf_counter()))
        throughput = self.successful / total_duration

        tpot = None
        if self.completion_tokens > 0:
            tpot = (sum(self.latencies_ms)) / self.completion_tokens

        decoding_tps = None
        if self.decode_ms > 0:
            decoding_tps = self.completion_tokens / (self.decode_ms / 1000)

        prefill_tps = None
        if self.prefill_ms > 0:
            prefill_tps = self.prompt_tokens / (self.prefill_ms / 1000)

        return ServiceMetric(
            service_id=self.service.id,
            service_name=self.service.name,
            total_requests=self.successful + self.failed,
            successful_requests=self.successful,
            failed_requests=self.failed,
            avg_latency_ms=avg_latency,
            p95_latency_ms=p95_latency,
            throughput_rps=throughput,
            tpot_ms_per_token=tpot,
            decoding_tps=decoding_tps,
            prefill_tps=prefill_tps,
            total_tokens=self.total_tokens,
            prompt_tokens=self.prompt_tokens,
            completion_tokens=self.completion_tokens,
        )


class BenchmarkManager:
    def __init__(self, store: ServiceStore) -> None:
        self.store = store
        self._benchmarks: Dict[str, BenchmarkResult] = {}
        self._lock = asyncio.Lock()

    def list_benchmarks(self) -> List[BenchmarkListItem]:
        return [
            BenchmarkListItem(
                id=benchmark.id,
                name=benchmark.name,
                status=benchmark.status,
                created_at=benchmark.created_at,
                service_count=len(benchmark.metrics),
                total_duration_ms=benchmark.total_duration_ms,
            )
            for benchmark in sorted(self._benchmarks.values(), key=lambda b: b.created_at, reverse=True)
        ]

    def get_benchmark(self, benchmark_id: str) -> Optional[BenchmarkResult]:
        return self._benchmarks.get(benchmark_id)

    async def create_benchmark(self, request: BenchmarkRequest) -> BenchmarkResult:
        benchmark_id = uuid.uuid4().hex
        result = BenchmarkResult(
            id=benchmark_id,
            name=request.name,
            created_at=datetime.utcnow(),
            status=BenchmarkStatus.PENDING,
            workload=request.workload,
            metrics=[],
        )
        async with self._lock:
            self._benchmarks[benchmark_id] = result
        asyncio.create_task(self._run_benchmark(benchmark_id, request))
        return result

    async def _run_benchmark(self, benchmark_id: str, request: BenchmarkRequest) -> None:
        benchmark = self._benchmarks[benchmark_id]
        benchmark.status = BenchmarkStatus.RUNNING
        start_time = time.perf_counter()
        try:
            metrics: List[ServiceMetric] = []
            for service_id in request.service_ids:
                service = self.store.get_service(service_id)
                if not service:
                    continue
                service_result = await self._run_service_benchmark(service, request.workload)
                metrics.append(service_result.to_service_metric())
            benchmark.metrics = metrics
            benchmark.status = BenchmarkStatus.COMPLETED
        except Exception as exc:  # pragma: no cover - safety net
            benchmark.status = BenchmarkStatus.FAILED
            benchmark.error = str(exc)
        finally:
            benchmark.total_duration_ms = (time.perf_counter() - start_time) * 1000

    async def _run_service_benchmark(
        self, service: LLMServiceConfig, workload: BenchmarkWorkload
    ) -> ServiceRunResult:
        result = ServiceRunResult(service, workload)
        semaphore = asyncio.Semaphore(workload.concurrency)
        total_requests = workload.total_requests

        async with httpx.AsyncClient(timeout=service.timeout_seconds) as client:
            async def worker(request_idx: int) -> None:
                payload_seed = random_payload(max(1, workload.prompt_tokens // 2))
                prompt_body = render_template(
                    workload.prompt_template,
                    {"payload": payload_seed},
                )
                prompt = generate_prompt(workload.prompt_tokens, prompt_body)
                body = render_template(
                    service.body_template,
                    {
                        "prompt": prompt,
                        "max_output_tokens": workload.completion_tokens,
                        "request_index": request_idx,
                        "service": service.name,
                    },
                )
                request_kwargs: Dict[str, Any] = {
                    "method": service.method.value if hasattr(service.method, "value") else str(service.method),
                    "url": service.endpoint,
                }
                if service.method == service.method.GET:
                    request_kwargs["params"] = body
                else:
                    request_kwargs["json"] = body
                if service.headers:
                    request_kwargs["headers"] = service.headers

                start = time.perf_counter()
                prompt_tokens = workload.prompt_tokens
                completion_tokens = workload.completion_tokens
                total_tokens = prompt_tokens + completion_tokens
                prefill_ms: Optional[float] = None
                decode_ms: Optional[float] = None
                try:
                    async with semaphore:
                        response = await client.request(**request_kwargs)
                    latency = (time.perf_counter() - start) * 1000
                    success = response.status_code < 400
                    response_json: Optional[Dict[str, Any]] = None
                    if success:
                        try:
                            response_json = response.json()
                        except ValueError:
                            response_json = None
                    if response_json:
                        usage = _extract_usage(response_json)
                        if usage:
                            prompt_tokens = usage.get("prompt_tokens", prompt_tokens)
                            completion_tokens = usage.get("completion_tokens", completion_tokens)
                            total_tokens = usage.get("total_tokens", prompt_tokens + completion_tokens)
                        timings = _extract_timings(response_json)
                        if timings:
                            prefill_ms = timings.get("prefill_ms")
                            decode_ms = timings.get("decode_ms")
                            if decode_ms is None and timings.get("decode_s") is not None:
                                decode_ms = timings["decode_s"] * 1000
                    if completion_tokens <= 0 and response_json:
                        output_text = _extract_output_text(response_json)
                        if output_text:
                            completion_tokens = approximate_tokens(output_text)
                            total_tokens = prompt_tokens + completion_tokens
                    if prefill_ms is None or decode_ms is None:
                        prefill_ms, decode_ms = _estimate_timings(prefill_ms, decode_ms, latency, prompt_tokens, completion_tokens)
                    result.record(
                        latency_ms=latency,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        prefill_ms=prefill_ms,
                        decode_ms=decode_ms,
                        success=success,
                    )
                except Exception:
                    latency = (time.perf_counter() - start) * 1000
                    result.record(
                        latency_ms=latency,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        prefill_ms=prefill_ms,
                        decode_ms=decode_ms,
                        success=False,
                    )

            await asyncio.gather(*(worker(i) for i in range(total_requests)))
        return result


def _extract_usage(payload: Dict[str, Any]) -> Optional[Dict[str, int]]:
    usage = payload.get("usage")
    if isinstance(usage, dict):
        result = {}
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            value = usage.get(key)
            if isinstance(value, (int, float)):
                result[key] = int(value)
        return result or None
    metrics = payload.get("metrics")
    if isinstance(metrics, dict):
        token_info = metrics.get("tokens")
        if isinstance(token_info, dict):
            result = {}
            for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                value = token_info.get(key)
                if isinstance(value, (int, float)):
                    result[key] = int(value)
            return result or None
    return None


def _extract_timings(payload: Dict[str, Any]) -> Optional[Dict[str, float]]:
    timings = payload.get("timings") or payload.get("metrics", {}).get("timings")
    if isinstance(timings, dict):
        result: Dict[str, float] = {}
        for key in ("prefill_ms", "decode_ms", "prefill_time_ms", "decode_time_ms"):
            value = timings.get(key)
            if isinstance(value, (int, float)):
                normalized_key = key
                if key == "prefill_time_ms":
                    normalized_key = "prefill_ms"
                if key == "decode_time_ms":
                    normalized_key = "decode_ms"
                result[normalized_key] = float(value)
        return result or None
    return None


def _extract_output_text(payload: Dict[str, Any]) -> Optional[str]:
    if isinstance(payload.get("output"), str):
        return payload["output"]
    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, dict):
            message = first.get("message")
            if isinstance(message, dict) and isinstance(message.get("content"), str):
                return message["content"]
            if isinstance(first.get("text"), str):
                return first["text"]
    return None


def _estimate_timings(
    prefill_ms: Optional[float],
    decode_ms: Optional[float],
    latency_ms: float,
    prompt_tokens: int,
    completion_tokens: int,
) -> tuple[Optional[float], Optional[float]]:
    if prefill_ms is not None and decode_ms is not None:
        return prefill_ms, decode_ms
    total_tokens = max(1, prompt_tokens + completion_tokens)
    if prefill_ms is None:
        prefill_ms = latency_ms * (prompt_tokens / total_tokens)
    if decode_ms is None:
        decode_ms = max(0.0, latency_ms - prefill_ms)
    return prefill_ms, decode_ms
