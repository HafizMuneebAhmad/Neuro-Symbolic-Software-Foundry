import asyncio
from uuid import uuid4

from foundry.mcp.security_tool import register_security_tool
from foundry.mcp.server import create_server


def test_scan_security_reports_finding_with_correct_source():
    artifact_id = str(uuid4())
    marker = "dummy-test-value"

    artifact = {
        "artifact_id": artifact_id,
        "task_id": str(uuid4()),
        "module_name": "settings",
        "files": [
            {
                "file_path": "settings.py",
                "content": f'# Test fixture\npassword = "{marker}"\n',
            },
            {"file_path": "helpers.py", "content": "count = 3\n"},
            {"file_path": "README.md", "content": "Project notes\n"},
        ],
    }

    server = create_server(register_security_tool)
    _, output = asyncio.run(
        server.call_tool("scan_security", {"artifacts": [artifact]})
    )

    assert output["files_scanned"] == 2
    finding, = output["findings"]
    assert finding["rule_id"] == "SEC001"
    assert finding["severity"] == "high"
    assert finding["artifact_id"] == artifact_id
    assert finding["file_path"] == "settings.py"
    assert finding["line_number"] == 2
    assert marker not in finding["message"]