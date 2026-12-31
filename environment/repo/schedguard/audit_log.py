"""Audit log serializer for SchedGuard (baseline — unredacted payload storage)."""

from __future__ import annotations

import copy
import json
from typing import Any

from schedguard.models import AuditRecord


class AuditLogger:
    """Stores workflow audit records without redacting sensitive keys or inline tokens."""

    def __init__(self) -> None:
        self.records: list[AuditRecord] = []

    def record(
        self,
        event: str,
        tenant_id: str,
        user_id: str,
        workflow_id: str,
        payload: dict[str, Any],
    ) -> AuditRecord:
        """Append an unredacted audit record."""
        entry = AuditRecord(
            event=event,
            tenant_id=tenant_id,
            user_id=user_id,
            workflow_id=workflow_id,
            payload=copy.deepcopy(payload),
        )
        self.records.append(entry)
        return entry

    def export_json(self) -> str:
        """Serialize recorded audit entries to JSON."""
        raw = [
            {
                "event": r.event,
                "tenant_id": r.tenant_id,
                "user_id": r.user_id,
                "workflow_id": r.workflow_id,
                "payload": r.payload,
            }
            for r in self.records
        ]
        return json.dumps(raw, sort_keys=True)
