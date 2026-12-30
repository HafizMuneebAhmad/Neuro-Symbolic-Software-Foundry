from collections.abc import Iterable

from foundry.agents.ast_code_analyzer import ASTCodeAnalyzer
from foundry.agents.security_rule_registry import SecurityRuleRegistry
from foundry.agents.hardcoded_secret_rule import HardcodedSecretRule
from foundry.agents.unsafe_execution_rule import UnsafeExecutionRule
from foundry.agents.file_access_rule import FileAccessRule
from foundry.agents.import_policy_rule import ImportPolicyRule
from foundry.schemas.code_artifact import ModuleCodeArtifact
from foundry.schemas.security_finding import SecurityFinding


class SecurityScanError(RuntimeError):
    pass


class SecurityScanningEngine:

    def __init__(
        self,
        registry: SecurityRuleRegistry | None = None,
        project_modules: Iterable[str] = (),
    ) -> None:

        self.registry = (
            registry
            if registry is not None
            else self.build_default_registry(project_modules)
        )

    @staticmethod
    def build_default_registry(
        project_modules: Iterable[str],
    ) -> SecurityRuleRegistry:

        registry = SecurityRuleRegistry()

        registry.register(HardcodedSecretRule())
        registry.register(UnsafeExecutionRule())
        registry.register(FileAccessRule())
        registry.register(
            ImportPolicyRule(project_modules=project_modules)
        )

        return registry

    def scan(
        self,
        artifacts: list[ModuleCodeArtifact],
    ) -> tuple[int, list[SecurityFinding]]:

        contexts = ASTCodeAnalyzer.analyze_all(artifacts)
        project_modules = {
            artifact.module_name
            for artifact in artifacts
        }
        rules = tuple(
            ImportPolicyRule(
                allowed_modules=rule.allowed_modules,
                project_modules=rule.project_modules | project_modules,
            )
            if isinstance(rule, ImportPolicyRule)
            else rule
            for rule in self.registry.get_all()
        )

        findings: list[SecurityFinding] = []

        for context in contexts:
            for rule in rules:
                try:
                    results = rule.analyze(context)

                    for finding in results:
                        if (
                            finding.artifact_id != context.artifact_id
                            or finding.file_path != context.file_path
                            or finding.rule_id != rule.rule_id
                            or finding.severity != rule.severity
                        ):
                            raise ValueError(
                                "Security finding identity mismatch."
                            )

                        findings.append(finding)

                except Exception as exc:
                    raise SecurityScanError(
                        f"Rule {rule.rule_id} failed while scanning "
                        f"{context.file_path}."
                    ) from exc

        return len(contexts), findings