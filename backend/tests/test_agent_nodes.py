from pathlib import Path
from typing import Any, Dict, List
import pytest
from pydantic import ValidationError

from app.agents.nodes.claim_extractor import make_claim_extractor_node
from app.agents.nodes.evidence_analyzer import make_evidence_analyzer_node
from app.agents.nodes.repo_analyzer import analyze_repository
from app.agents.nodes.review_coordinator import make_review_coordinator_node
from app.agents.state import ReviewAgentState
from app.schemas.agent import (
    ClaimCategory,
    ClaimEvidenceResult,
    ClaimExtractionOutput,
    CodeEvidenceItem,
    CodeSnippet,
    CoordinatorOutput,
    EvidenceStatus,
    ExtractedClaim,
    RepositoryInventory,
)
from app.schemas.finding import FindingClassification, FindingSeverity
from app.services.llm_service import (
    BaseLLMProvider,
    DeterministicMockLLMProvider,
    LLMServiceError,
    get_llm_provider,
)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
SAMPLE_PROJECTS_DIR = BASE_DIR / "sample_projects"


def test_repo_inventory_excludes_irrelevant_dirs(tmp_path: Path):
    repo = tmp_path / "sample_repo"
    repo.mkdir()
    (repo / "README.md").write_text("# Demo\n- Implements `compute_sum` in `app.py`.\n")
    (repo / "app.py").write_text("def compute_sum(a, b):\n    return a + b\n")
    (repo / "requirements.txt").write_text("fastapi>=0.115.0\n")
    (repo / "BOM.csv").write_text("Item,Part Number\n1,ESP32\n")
    (repo / "config.yaml").write_text("port: 8000\n")
    tests_dir = repo / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_app.py").write_text("def test_ok():\n    assert True\n")

    # Ignored directories that must NOT be inventoried
    for ignored in [".git", "node_modules", ".venv", "build", "dist", "__pycache__"]:
        d = repo / ignored
        d.mkdir()
        (d / "noise.py").write_text("noise = 1\n")

    inventory, readme_text, readme_file = analyze_repository(repo)

    assert inventory.project_type == "python"
    assert "Python" in inventory.languages
    assert readme_file == "README.md"
    assert readme_text is not None and "compute_sum" in readme_text
    assert "README.md" in inventory.readme_files
    assert "app.py" in inventory.source_files
    assert "tests/test_app.py" in inventory.test_files
    assert "requirements.txt" in inventory.manifest_files
    assert "BOM.csv" in inventory.bom_files
    assert "config.yaml" in inventory.config_files

    all_paths = [f.relative_path for f in inventory.files]
    assert not any(
        p.startswith((".git/", "node_modules/", ".venv/", "build/", "dist/", "__pycache__/"))
        for p in all_paths
    )


def test_claim_extractor_preserves_text_and_unique_ids():
    provider = DeterministicMockLLMProvider()
    readme = (
        "# Robot Firmware\n\n"
        "- Drives the L298N motor PWM on Pin 9.\n"
        "- Streams telemetry over Serial at 9600 baud.\n"
        "- Reads pressure from the BMP280 sensor.\n"
    )
    output = provider.extract_claims(readme, "README.md", {"project_type": "platformio"})

    assert len(output.claims) == 3
    ids = [c.claim_id for c in output.claims]
    assert len(ids) == len(set(ids))
    assert ids == ["CLAIM-001", "CLAIM-002", "CLAIM-003"]
    assert output.claims[0].original_text == "Drives the L298N motor PWM on Pin 9."
    assert output.claims[0].category == ClaimCategory.HARDWARE_PIN
    assert output.claims[1].category == ClaimCategory.HARDWARE_PIN
    assert output.claims[2].category == ClaimCategory.COMPONENT_BOM


def test_claim_extractor_never_invents_claims_when_readme_missing(tmp_path: Path):
    repo = tmp_path / "no_readme"
    repo.mkdir()
    (repo / "main.py").write_text("print('hi')\n")

    inventory, readme_text, readme_file = analyze_repository(repo)
    assert readme_text is None
    assert readme_file is None

    state = ReviewAgentState(
        review_id="rev-no-readme",
        repo_path=str(repo),
        inventory=inventory,
        readme_text=readme_text,
        readme_source_file=readme_file,
    )
    node = make_claim_extractor_node(DeterministicMockLLMProvider())
    update = node(state)
    assert update["claims"] == []
    assert update["traces"][-1].status == "SKIPPED"


def test_evidence_analyzer_verified_contradicted_and_insufficient():
    repo = SAMPLE_PROJECTS_DIR / "bad_bom_arduino_project"
    inventory, readme_text, readme_file = analyze_repository(repo)
    provider = DeterministicMockLLMProvider()

    state = ReviewAgentState(
        review_id="rev-arduino",
        repo_path=str(repo),
        inventory=inventory,
        readme_text=readme_text,
        readme_source_file=readme_file,
    )
    claim_update = make_claim_extractor_node(provider)(state)
    state = state.model_copy(update=claim_update)

    evidence_update = make_evidence_analyzer_node(provider)(state)
    results = evidence_update["evidence_results"]
    by_text = {r.claim_text: r for r in results}

    # 1. Contradicted claim: README claims Pin 9, src/main.cpp defines MOTOR_PWM_PIN 5 on line 4
    pin_res = next(r for t, r in by_text.items() if "Pin 9" in t)
    assert pin_res.status == EvidenceStatus.CONTRADICTED
    assert len(pin_res.evidence_items) >= 1
    assert pin_res.evidence_items[0].file_path == "src/main.cpp"
    assert pin_res.evidence_items[0].line_number == 4
    assert "MOTOR_PWM_PIN 5" in pin_res.evidence_items[0].snippet

    # 2. Verified claim: README claims 9600 baud, src/main.cpp calls Serial.begin(9600) on line 8
    baud_res = next(r for t, r in by_text.items() if "9600 baud" in t)
    assert baud_res.status == EvidenceStatus.VERIFIED
    assert baud_res.evidence_items[0].file_path == "src/main.cpp"
    assert baud_res.evidence_items[0].line_number == 8

    # 3. Insufficient evidence: BMP280 mentioned in README but absent from firmware source
    bmp_res = next(r for t, r in by_text.items() if "BMP280" in t)
    assert bmp_res.status == EvidenceStatus.INSUFFICIENT_EVIDENCE
    assert bmp_res.evidence_items == []


class _HallucinatingLLMProvider(BaseLLMProvider):
    """Test double that attempts to fabricate non-existent file evidence."""

    def extract_claims(self, readme_text: str, source_file: str, repo_context: Dict[str, Any]) -> ClaimExtractionOutput:
        return ClaimExtractionOutput(
            claims=[
                ExtractedClaim(
                    claim_id="CLAIM-001",
                    original_text="Uses quantum encryption in crypto.py.",
                    category=ClaimCategory.SECURITY,
                    source_file=source_file,
                )
            ]
        )

    def analyze_claim_evidence(
        self,
        claim: ExtractedClaim,
        candidate_snippets: List[CodeSnippet],
        execution_context: Dict[str, Any],
    ) -> ClaimEvidenceResult:
        # Deliberately cites a non-existent file to verify the anti-hallucination guardrail
        return ClaimEvidenceResult(
            claim_id=claim.claim_id,
            claim_text=claim.original_text,
            status=EvidenceStatus.VERIFIED,
            confidence=0.99,
            evidence_items=[
                CodeEvidenceItem(
                    file_path="src/does_not_exist.py",
                    line_number=42,
                    snippet="encrypt()",
                    supports_claim=True,
                    explanation="Fabricated proof.",
                )
            ],
            reasoning="Claimed verified with fake file.",
        )

    def coordinate_review(
        self,
        inventory: RepositoryInventory,
        claims: List[ExtractedClaim],
        evidence_results: List[ClaimEvidenceResult],
        execution_summary: Dict[str, Any],
    ) -> CoordinatorOutput:
        return DeterministicMockLLMProvider().coordinate_review(
            inventory, claims, evidence_results, execution_summary
        )


def test_grounding_guardrail_blocks_fabricated_evidence(tmp_path: Path):
    repo = tmp_path / "grounding_repo"
    repo.mkdir()
    (repo / "README.md").write_text("# App\n- Uses quantum encryption in crypto.py.\n")
    (repo / "app.py").write_text("print('hello')\n")

    inventory, readme_text, readme_file = analyze_repository(repo)
    hallucinating = _HallucinatingLLMProvider()

    state = ReviewAgentState(
        review_id="rev-grounding",
        repo_path=str(repo),
        inventory=inventory,
        readme_text=readme_text,
        readme_source_file=readme_file,
    )
    state = state.model_copy(update=make_claim_extractor_node(hallucinating)(state))
    update = make_evidence_analyzer_node(hallucinating)(state)

    result = update["evidence_results"][0]
    assert result.status == EvidenceStatus.INSUFFICIENT_EVIDENCE
    assert result.evidence_items == []
    assert "downgraded to INSUFFICIENT_EVIDENCE" in result.reasoning


def test_review_coordinator_distinguishes_verified_vs_suggested():
    repo = SAMPLE_PROJECTS_DIR / "bad_bom_arduino_project"
    inventory, readme_text, readme_file = analyze_repository(repo)
    provider = DeterministicMockLLMProvider()

    state = ReviewAgentState(
        review_id="rev-coord",
        repo_path=str(repo),
        inventory=inventory,
        readme_text=readme_text,
        readme_source_file=readme_file,
    )
    state = state.model_copy(update=make_claim_extractor_node(provider)(state))
    state = state.model_copy(update=make_evidence_analyzer_node(provider)(state))
    coord_update = make_review_coordinator_node(provider)(state)

    findings = coord_update["findings"]
    assert coord_update["verdict_recommendation"] == "FAIL"

    verified_findings = [f for f in findings if f.classification == FindingClassification.VERIFIED]
    suggested_findings = [f for f in findings if f.classification == FindingClassification.SUGGESTED]

    assert len(verified_findings) >= 1
    assert any(f.evidence_status == EvidenceStatus.CONTRADICTED and f.severity == FindingSeverity.HIGH for f in verified_findings)
    assert len(suggested_findings) >= 1
    assert any(f.evidence_status == EvidenceStatus.INSUFFICIENT_EVIDENCE for f in suggested_findings)


def test_pydantic_schema_validation():
    with pytest.raises(ValidationError):
        ClaimEvidenceResult(
            claim_id="CLAIM-001",
            claim_text="Test",
            status=EvidenceStatus.VERIFIED,
            confidence=1.5,  # Out of [0, 1] bounds
            reasoning="Invalid confidence",
        )


def test_llm_provider_error_on_missing_api_key(monkeypatch):
    monkeypatch.setattr("app.services.llm_service.settings.OPENAI_API_KEY", None)
    with pytest.raises(LLMServiceError, match="OPENAI_API_KEY"):
        get_llm_provider("openai")
