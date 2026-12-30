"""Run from the Foundry repo root. Live checks are explicit subcommands."""
import argparse
import os
import runpy
import secrets
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

from dotenv import dotenv_values, load_dotenv

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".env"
sys.path.insert(0, str(ROOT / "src"))


def setup():
    template_path = ROOT / "foundry.env.example"
    if not template_path.is_file():
        raise FileNotFoundError(f"Setup template missing: {template_path}")

    template = dotenv_values(template_path, interpolate=False)
    existing = dotenv_values(ENV, interpolate=False)
    generated = {
        "FOUNDRY_MCP_TOKEN": secrets.token_urlsafe(48),
        "FOUNDRY_GITHUB_WEBHOOK_SECRET": secrets.token_urlsafe(48),
        "FOUNDRY_PROJECT_ID": str(uuid4()),
    }

    lines = []
    for key, default in template.items():
        if key in existing and (existing[key] or key not in generated):
            continue

        value = generated.get(key, default or "")
        escaped = value.replace("\\", "\\\\").replace("'", "\\'")
        lines.append(f"{key}='{escaped}'\n")

    if lines:
        with ENV.open("a", encoding="utf-8") as file:
            if file.tell() > 0:
                file.write("\n")
            file.writelines(lines)

    print("Local .env prepared. Existing populated entries preserved.")


def required(name):
    value = os.environ.get(name)
    if not value or not value.strip():
        raise ValueError(f"Missing {name}")
    return value


def local_path(name):
    return (ROOT / Path(required(name)).expanduser()).resolve()


def load_environment():
    load_dotenv(ENV, override=False, interpolate=False)


def chat_model():
    from langchain_google_genai import ChatGoogleGenerativeAI
    api_key = required("GOOGLE_API_KEY")
    return ChatGoogleGenerativeAI(
        model=required("FOUNDRY_CHAT_MODEL"),
        google_api_key=api_key,
        timeout=45,
        max_retries=1,
    )


def github_config():
    from foundry.core.github_config import GitHubConfig
    flag = os.getenv("FOUNDRY_ALLOW_AUTO_MERGE", "0")
    if flag not in {"0", "1"}:
        raise ValueError("FOUNDRY_ALLOW_AUTO_MERGE must be 0 or 1")
    return GitHubConfig.model_validate({
        "app": {
            "app_id": int(required("FOUNDRY_GITHUB_APP_ID")),
            "installation_id": int(required("FOUNDRY_GITHUB_INSTALLATION_ID")),
        },
        "repository": {
            "owner": required("FOUNDRY_GITHUB_OWNER"),
            "name": required("FOUNDRY_GITHUB_REPO"),
            "base_branch": required("FOUNDRY_GITHUB_BASE_BRANCH"),
            "allow_auto_merge": flag == "1",
        },
    })


def github_client(config):
    from foundry.core.github_auth import GitHubAppAuthenticator
    key_name = config.app.private_key_env
    if not os.getenv(key_name):
        os.environ[key_name] = local_path("FOUNDRY_GITHUB_PRIVATE_KEY_FILE").read_text(
            encoding="utf-8"
        )
    return GitHubAppAuthenticator(config.app).open_client()


def memory():
    from foundry.memory.project_memory import ProjectMemory
    from foundry.memory.retriever import FailurePatternRetriever
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    api_key = required("GOOGLE_API_KEY")
    dims = int(required("FOUNDRY_EMBEDDING_DIMENSIONS"))
    embeddings = GoogleGenerativeAIEmbeddings(
        model=required("FOUNDRY_EMBEDDING_MODEL"),
        google_api_key=api_key,
    )
    project = ProjectMemory(
        local_path("FOUNDRY_MEMORY_ROOT"),
        UUID(required("FOUNDRY_PROJECT_ID")),
    )
    adapter = project.vectors(
        embeddings,
        embedding_space=required("FOUNDRY_EMBEDDING_SPACE"),
        dimensions=dims,
    )
    return project, FailurePatternRetriever(adapter)


@asynccontextmanager
async def open_runner():
    import docker
    from foundry.agents.architect_agent import ArchitectAgent
    from foundry.agents.formal_specifier_agent import FormalSpecifierAgent
    from foundry.agents.coder_agent import CoderAgent
    from foundry.agents.registry import AgentRegistry
    from foundry.agents.security_auditor_agent import SecurityAuditorAgent
    from foundry.agents.verifier_agent import VerifierAgent
    from foundry.core.orchestrator import FoundryOrchestrator
    from foundry.core.sandbox_config import SandboxConfig
    from foundry.graph.workflow_runner import FoundryWorkflowRunner
    from foundry.memory.agent_context import AgentMemoryContext
    from foundry.sandbox.execution_service import SandboxExecutionService

    model = chat_model()
    project, retriever = memory()
    registry = AgentRegistry()
    for agent in (
        ArchitectAgent(model),
        FormalSpecifierAgent(model),
        CoderAgent(model, memory_context=AgentMemoryContext(retriever)),
        VerifierAgent(),
        SecurityAuditorAgent(),
    ):
        registry.register(agent)
    docker_client = docker.from_env()
    try:
        service = SandboxExecutionService(
            docker_client,
            SandboxConfig(image=required("FOUNDRY_RUNNER_IMAGE")),
        )
        async with project.checkpointer() as saver:
            yield FoundryWorkflowRunner(FoundryOrchestrator(registry), service, checkpointer=saver)
    finally:
        docker_client.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["setup", "github", "llm", "docker", "mcp"])
    command = parser.parse_args().command
    if command == "setup":
        setup()
        return
    load_environment()
    if command == "github":
        from foundry.core.github_target import GitHubTargetValidator
        config = github_config()
        target = config.repository
        with github_client(config) as client:
            checked = GitHubTargetValidator(target).validate(
                client,
                full_name=f"{target.owner}/{target.name}",
                branch=target.base_branch,
            )
            print(f"GitHub OK: {checked.full_name} ({checked.branch})")
    elif command == "llm":
        from pydantic import BaseModel
        class Probe(BaseModel):
            answer: str
        reply = chat_model().with_structured_output(Probe).invoke("Return OK in the answer field.")
        if not isinstance(reply, Probe) or not reply.answer:
            raise RuntimeError("No structured model response")
        print("Google Gemini structured output OK")
    elif command == "docker":
        import docker
        client = docker.from_env()
        try:
            client.ping()
            client.images.get(required("FOUNDRY_RUNNER_IMAGE"))
            print("Docker daemon and runner image OK")
        finally:
            client.close()
    else:
        workspace = local_path("FOUNDRY_WORKSPACE_ROOT")
        private_paths = [ENV.resolve()]
        if os.getenv("FOUNDRY_GITHUB_PRIVATE_KEY_FILE"):
            private_paths.append(local_path("FOUNDRY_GITHUB_PRIVATE_KEY_FILE"))
        if any(path.is_relative_to(workspace) for path in private_paths):
            raise ValueError("Select a tool workspace outside the .env and private key locations")
        workspace.mkdir(parents=True, exist_ok=True)
        os.environ["FOUNDRY_WORKSPACE_ROOT"] = str(workspace)
        runpy.run_module("foundry.mcp.server", run_name="__main__")


if __name__ == "__main__":
    main()