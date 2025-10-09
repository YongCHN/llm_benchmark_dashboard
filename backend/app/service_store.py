from __future__ import annotations

from typing import Dict, List, Optional

from .models import LLMServiceConfig


class ServiceStore:
    """In-memory registry for configured LLM services."""

    def __init__(self) -> None:
        self._services: Dict[str, LLMServiceConfig] = {}

    def list_services(self) -> List[LLMServiceConfig]:
        return list(self._services.values())

    def get_service(self, service_id: str) -> Optional[LLMServiceConfig]:
        return self._services.get(service_id)

    def upsert_service(self, service: LLMServiceConfig) -> LLMServiceConfig:
        self._services[service.id] = service
        return service

    def delete_service(self, service_id: str) -> None:
        if service_id in self._services:
            del self._services[service_id]
