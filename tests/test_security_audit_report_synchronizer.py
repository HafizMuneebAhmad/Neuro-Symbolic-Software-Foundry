from uuid import uuid4

import pytest

from foundry.agents.security_audit_report_builder import SecurityAuditReportBuilder
from foundry.agents.security_scanning_engine import SecurityScanningEngine
from foundry.graph.security_audit_report_synchronizer import (
    SecurityAuditReportSynchronizer,
)
from foundry.schemas.code_artifact import GeneratedFile, ModuleCodeArtifact


@pytest.fixture
def scanned_report():
    artifact = ModuleCodeArtifact(
        task_id=uuid4(),
        module_name="core",
        files=[GeneratedFile(file_path="core.py", content='API_KEY = "dummy-value"')],
    )
    engine = SecurityScanningEngine()
    count, findings = engine.scan([artifact])
    report = SecurityAuditReportBuilder.build(uuid4(), uuid4(), count, findings)
    return report, [artifact], engine


def test_accepts_matching_blocked_report(scanned_report):
    report, artifacts, engine = scanned_report

    assert report.status == "blocked"
    SecurityAuditReportSynchronizer.validate_scan(report, artifacts, engine)


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"findings": ()}, "findings differ"),
        ({"files_scanned": 2}, "file count differs"),
    ],
)
def test_rejects_modified_scan(scanned_report, change, error):
    report, artifacts, engine = scanned_report
    modified = report.model_copy(update=change)

    with pytest.raises(ValueError, match=error):
        SecurityAuditReportSynchronizer.validate_scan(modified, artifacts, engine)