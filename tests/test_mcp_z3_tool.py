import asyncio
from uuid import uuid4

import pytest

from foundry.mcp.server import create_server
from foundry.mcp.z3_tool import register_z3_tool


@pytest.mark.parametrize(
    ("return_expression", "expected_status"),
    [
        ("x + 1", "proven"),
        ("x - 1", "disproven"),
    ],
)
def test_z3_verify_through_mcp(return_expression, expected_status):
    task_id = str(uuid4())
    specification_id = str(uuid4())
    plan_id = str(uuid4())
    property_id = str(uuid4())

    arguments = {
        "specification": {
            "specification_id": specification_id,
            "task_id": task_id,
            "constraints": [
                {
                    "constraint_id": "POST-001",
                    "description": "The result equals the input plus one.",
                    "expression": "(= result (+ x 1))",
                    "constraint_type": "postcondition",
                    "variables": ["x", "result"],
                }
            ],
        },
        "plan": {
            "plan_id": plan_id,
            "specification_id": specification_id,
            "properties": [
                {
                    "property_id": property_id,
                    "constraint_id": "POST-001",
                    "target": {
                        "module_name": "calculator",
                        "file_path": "calculator.py",
                        "function_name": "increment",
                        "parameters": ["x"],
                    },
                }
            ],
        },
        "artifacts": [
            {
                "task_id": task_id,
                "module_name": "calculator",
                "files": [
                    {
                        "file_path": "calculator.py",
                        "content": (
                            "def increment(x: int) -> int:\n"
                            f"    return {return_expression}\n"
                        ),
                    }
                ],
            }
        ],
    }

    server = create_server(register_z3_tool)
    _, output = asyncio.run(server.call_tool("z3_verify", arguments))

    assert output["specification_id"] == specification_id
    assert output["plan_id"] == plan_id
    result, = output["results"]
    assert result["property_id"] == property_id
    assert result["constraint_id"] == "POST-001"
    assert result["status"] == expected_status