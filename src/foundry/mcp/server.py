import os
from collections.abc import Callable
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from foundry.mcp.file_writer import WorkspaceFileWriter
from foundry.mcp.filesystem import WorkspaceFileReader

from foundry.mcp.git_tools import GitRepositoryTools
from foundry.mcp.z3_tool import register_z3_tool
from contextlib import ExitStack

from foundry.mcp.sandbox_tool import SandboxTool
from foundry.schemas.sandbox_execution import SandboxExecutionRequest
from foundry.mcp.security_tool import register_security_tool
from foundry.mcp.memory_tool import MemorySearchTool
from foundry.memory.retriever import FailurePatternRetriever
from foundry.mcp.tool_access import AuthorizedFastMCP, ToolAccessPolicy

from foundry.mcp.timed_server import TimedFastMCP
from foundry.mcp.audit import configure_audit_logging


ToolRegistrar = Callable[[FastMCP], None]


def create_server(
    *registrars: ToolRegistrar,
    workspace_root: Path | None = None,
    allow_write: bool = False,
    memory_retriever: FailurePatternRetriever | None = None,
    access_policy: ToolAccessPolicy | None = None,
) -> FastMCP:
    if access_policy is None:
        server = TimedFastMCP("software-foundry")
    else:
        server = AuthorizedFastMCP("software-foundry", access_policy)
        
    if memory_retriever is not None:
        MemorySearchTool(memory_retriever).register(server)

    if allow_write and workspace_root is None:
        raise ValueError("Write access requires a workspace root.")

    if workspace_root is not None:
        WorkspaceFileReader(workspace_root).register(server)
        GitRepositoryTools(workspace_root).register(server)

        if allow_write:
            WorkspaceFileWriter(workspace_root).register(server)

    for register_tools in registrars:
        register_tools(server)

    return server

if __name__ == "__main__":
    configure_audit_logging()    
    configured_root = os.environ.get("FOUNDRY_WORKSPACE_ROOT")
    root = Path(configured_root) if configured_root else None

    snapshot_path = os.environ.get("FOUNDRY_SANDBOX_SNAPSHOT")
    image = os.environ.get("FOUNDRY_SANDBOX_IMAGE")

    if bool(snapshot_path) != bool(image):
        raise ValueError(
            "Set FOUNDRY_SANDBOX_SNAPSHOT and FOUNDRY_SANDBOX_IMAGE together."
        )

    with ExitStack() as resources:
        registrars: list[ToolRegistrar] = [
            register_z3_tool,
            register_security_tool,
        ]
        if snapshot_path and image:
            import docker

            from foundry.core.sandbox_config import SandboxConfig
            from foundry.sandbox.execution_service import SandboxExecutionService

            snapshot = SandboxExecutionRequest.model_validate_json(
                Path(snapshot_path).read_bytes()
            )
            client = docker.from_env()
            resources.callback(client.close)

            service = SandboxExecutionService(client, SandboxConfig(image=image))
            registrars.append(SandboxTool(service, snapshot).register)

        create_server(
            *registrars,
            workspace_root=root,
            allow_write=os.environ.get("FOUNDRY_ALLOW_WRITE") == "1",
            access_policy=ToolAccessPolicy.from_env(),
        ).run(transport="stdio")