from unittest.mock import Mock
from uuid import uuid4

import pytest
from langchain_core.embeddings import Embeddings

from foundry.memory.vector_adapter import VectorMemoryAdapter
from foundry.schemas.failure_pattern import FailurePattern


def test_vectors_survive_reopen_and_remain_scoped(tmp_path):
    model = Mock(spec=Embeddings)
    model.embed_documents.return_value = [[0.6, 0.8]]
    model.embed_query.return_value = [1.0, 0.0]
    path = tmp_path / "memory.sqlite"

    def open_adapter(space):
        return VectorMemoryAdapter(path, model, embedding_space=space, dimensions=2)

    pattern = FailurePattern(
        request_id=uuid4(),
        stage="verification",
        summary="Increment returns the original input.",
        source_record_ids=(uuid4(),),
    )
    open_adapter("test-model-v1").save(pattern)

    reopened = open_adapter("test-model-v1")
    assert reopened.load(pattern.request_id) == [(pattern, (0.6, 0.8))]
    assert reopened.load(uuid4()) == []
    assert open_adapter("test-model-v2").load(pattern.request_id) == []
    assert reopened.embed_query("increment failed") == (1.0, 0.0)
    model.embed_documents.assert_called_once_with([pattern.summary])
    model.embed_query.assert_called_once_with("increment failed")


def test_invalid_embedding_cannot_overwrite_saved_pattern(tmp_path):
    model = Mock(spec=Embeddings)
    model.embed_documents.side_effect = [[[1.0, 0.0]], [[1.0]]]
    adapter = VectorMemoryAdapter(
        tmp_path / "memory.sqlite", model, embedding_space="test-v1", dimensions=2
    )
    pattern = FailurePattern(
        request_id=uuid4(),
        stage="coding",
        summary="Declared interface is missing.",
        source_record_ids=(uuid4(),),
    )
    adapter.save(pattern)

    changed = pattern.model_copy(update={"summary": "Updated failure summary."})
    with pytest.raises(ValueError, match="dimension mismatch"):
        adapter.save(changed)

    assert adapter.load(pattern.request_id) == [(pattern, (1.0, 0.0))]