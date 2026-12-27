import pytest
from pydantic import ValidationError

from foundry.mcp.schemas import ReadFileInput, ReadFileOutput


@pytest.mark.parametrize(
    "payload",
    [
        {"path": "   "},
        {"path": 123},
        {"path": "README.md", "unexpected": True},
    ],
)
def test_read_file_input_rejects_invalid_payload(payload):
    with pytest.raises(ValidationError):
        ReadFileInput.model_validate(payload)


def test_read_file_output_accepts_empty_file():
    payload = {"path": "empty.txt", "content": "", "byte_count": 0}

    assert ReadFileOutput.model_validate(payload).model_dump() == payload


def test_read_file_output_rejects_negative_byte_count():
    with pytest.raises(ValidationError):
        ReadFileOutput(path="README.md", content="", byte_count=-1)