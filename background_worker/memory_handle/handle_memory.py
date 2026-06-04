from __future__ import annotations

from contracts.memory import MemoryRecord
from memory.api_layer import MemoryApi, memory_record_from_dict
from memory.extract import MemoryExtractor


class MemoryEventHandler:
    def __init__(
        self,
        memory_api: MemoryApi,
        extractor: MemoryExtractor | None = None,
        model_registry: object | None = None,
    ) -> None:
        self.memory_api = memory_api
        self.extractor = extractor or MemoryExtractor(model_registry=model_registry)

    def extract_and_write(self, payload: dict, trace_id: str) -> list[str]:
        records = self.extractor.extract(
            payload.get("dialogue") or {},
            user_id=str(payload.get("user_id") or "01"),
            trace_id=trace_id,
            memory_hints=payload.get("memory_hints") or [],
        )
        return [self.memory_api.write(record) for record in records]

    def write_payload(self, payload: dict) -> list[str]:
        raw_records = payload.get("records")
        if raw_records is None:
            raw_records = [payload.get("record")]
        ids: list[str] = []
        for raw in raw_records:
            if isinstance(raw, MemoryRecord):
                record = raw
            elif isinstance(raw, dict):
                record = memory_record_from_dict(raw)
            else:
                continue
            ids.append(self.memory_api.write(record))
        return ids
