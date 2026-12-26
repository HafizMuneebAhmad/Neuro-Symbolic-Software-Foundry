from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from uuid import uuid4

from langchain_core.embeddings import Embeddings

from foundry.memory.retention import MemoryRetentionPolicy
from foundry.memory.vector_adapter import VectorMemoryAdapter
from foundry.schemas.failure_pattern import FailurePattern


def test_retention_merges_evidence_and_preserves_other_requests(tmp_path):
    now = datetime(2026, 12, 26, tzinfo=timezone.utc)
    request_id, other_id = uuid4(), uuid4()

    model = Mock(spec=Embeddings)
    model.embed_documents.return_value = [[1.0, 0.0]]
    adapter = VectorMemoryAdapter(
        tmp_path / "memory.sqlite",
        model,
        embedding_space="test-v1",
        dimensions=2,
    )

    def save(owner, summary, days_old):
        pattern = FailurePattern(
            request_id=owner,
            stage="verification",
            summary=summary,
            source_record_ids=(uuid4(),),
            created_at=now - timedelta(days=days_old),
        )
        adapter.save(pattern)
        return pattern

    newest = save(request_id, "Incorrect increment.", 1)
    duplicate = save(request_id, "Incorrect increment.", 3)
    save(request_id, "Missing interface.", 2)
    save(request_id, "Expired failure.", 31)
    other = save(other_id, "Incorrect increment.", 31)

    policy = MemoryRetentionPolicy(max_age=timedelta(days=30), max_patterns=1)

    assert adapter.apply_retention(request_id, policy, now=now) == 3

    (stored, vector), = adapter.load(request_id)
    assert stored.pattern_id == newest.pattern_id
    assert stored.source_record_ids == (
        *newest.source_record_ids,
        *duplicate.source_record_ids,
    )
    assert vector == (1.0, 0.0)
    assert adapter.load(other_id) == [(other, (1.0, 0.0))]
    assert adapter.apply_retention(request_id, policy, now=now) == 0


def test_age_cutoff_keeps_the_exact_boundary():
    now = datetime(2026, 12, 26, tzinfo=timezone.utc)
    request_id = uuid4()
    boundary = FailurePattern(
        request_id=request_id,
        stage="coding",
        summary="Missing interface.",
        source_record_ids=(uuid4(),),
        created_at=now - timedelta(days=30),
    )
    expired = boundary.model_copy(
        update={
            "pattern_id": uuid4(),
            "created_at": boundary.created_at - timedelta(microseconds=1),
        }
    )

    kept = MemoryRetentionPolicy().select(
        [expired, boundary], request_id=request_id, now=now
    )

    assert kept == [boundary]