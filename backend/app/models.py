from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, HttpUrl, root_validator


class HttpMethod(str, enum.Enum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"


class LLMServiceConfig(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    name: str
    endpoint: HttpUrl | str
    method: HttpMethod = HttpMethod.POST
    headers: Dict[str, str] = Field(default_factory=dict)
    body_template: Dict[str, Any] = Field(
        default_factory=lambda: {"prompt": "{{prompt}}", "max_tokens": "{{max_output_tokens}}"}
    )
    description: Optional[str] = None
    timeout_seconds: float = 30.0

    @root_validator(pre=True)
    def ensure_endpoint(cls, values: Dict[str, Any]) -> Dict[str, Any]:
        endpoint = values.get("endpoint")
        if isinstance(endpoint, str) and endpoint.strip() == "":
            raise ValueError("Endpoint must not be empty")
        return values


class BenchmarkWorkload(BaseModel):
    prompt_tokens: int = Field(..., gt=0)
    completion_tokens: int = Field(..., ge=0)
    concurrency: int = Field(..., gt=0)
    total_requests: int = Field(..., gt=0)
    prompt_template: str = Field(
        default=(
            "You are benchmarking an LLM. Provide a structured answer to the following request: "
            "{{payload}}"
        )
    )


class BenchmarkStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ServiceMetric(BaseModel):
    service_id: str
    service_name: str
    total_requests: int
    successful_requests: int
    failed_requests: int
    avg_latency_ms: float
    p95_latency_ms: float
    throughput_rps: float
    tpot_ms_per_token: Optional[float]
    decoding_tps: Optional[float]
    prefill_tps: Optional[float]
    total_tokens: int
    prompt_tokens: int
    completion_tokens: int


class BenchmarkResult(BaseModel):
    id: str
    name: str
    created_at: datetime
    status: BenchmarkStatus
    workload: BenchmarkWorkload
    metrics: List[ServiceMetric] = Field(default_factory=list)
    error: Optional[str] = None
    total_duration_ms: Optional[float] = None


class BenchmarkRequest(BaseModel):
    name: str
    service_ids: List[str]
    workload: BenchmarkWorkload


class BenchmarkListItem(BaseModel):
    id: str
    name: str
    status: BenchmarkStatus
    created_at: datetime
    service_count: int
    total_duration_ms: Optional[float]


class PromptPreviewRequest(BaseModel):
    prompt_tokens: int
    prompt_template: str


class PromptPreviewResponse(BaseModel):
    preview: str
