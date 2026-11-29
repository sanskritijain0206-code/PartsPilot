import logging
import time
from typing import Dict, List, Set

from app.agents.state import ReviewAgentState
from app.config import settings
from app.schemas.agent import ExtractedClaim, NodeExecutionTrace
from app.services.llm_service import BaseLLMProvider

logger = logging.getLogger("partspilot.agents.claim_extractor")


def make_claim_extractor_node(llm_provider: BaseLLMProvider):
    """Creates the LangGraph node callable for Node 2: README Claim Extractor."""

    def claim_extractor_node(state: ReviewAgentState) -> Dict:
        start = time.time()
        traces = list(state.traces)

        if state.fatal_error or state.inventory is None:
            return {"traces": traces}

        if not state.readme_text or not state.readme_text.strip():
            duration_ms = int((time.time() - start) * 1000)
            traces.append(
                NodeExecutionTrace(
                    node="claim_extractor",
                    status="SKIPPED",
                    duration_ms=duration_ms,
                    summary="No README content available; 0 claims extracted.",
                )
            )
            return {"claims": [], "traces": traces}

        try:
            repo_context = {
                "project_type": state.inventory.project_type,
                "languages": state.inventory.languages,
                "manifest_files": state.inventory.manifest_files,
            }
            output = llm_provider.extract_claims(
                readme_text=state.readme_text,
                source_file=state.readme_source_file or "README.md",
                repo_context=repo_context,
            )

            # Enforce uniqueness of claim IDs and cap total count
            seen_ids: Set[str] = set()
            validated_claims: List[ExtractedClaim] = []
            for idx, claim in enumerate(output.claims[: settings.AGENT_MAX_CLAIMS], start=1):
                cid = claim.claim_id.strip() if claim.claim_id else f"CLAIM-{idx:03d}"
                if cid in seen_ids:
                    cid = f"CLAIM-{idx:03d}"
                seen_ids.add(cid)

                text = claim.original_text.strip()
                if not text:
                    continue

                validated_claims.append(
                    claim.model_copy(
                        update={
                            "claim_id": cid,
                            "original_text": text,
                            "source_file": claim.source_file or state.readme_source_file or "README.md",
                        }
                    )
                )

            duration_ms = int((time.time() - start) * 1000)
            traces.append(
                NodeExecutionTrace(
                    node="claim_extractor",
                    status="SUCCESS",
                    duration_ms=duration_ms,
                    summary=f"Extracted {len(validated_claims)} claim(s) from {state.readme_source_file}.",
                )
            )
            return {"claims": validated_claims, "traces": traces}

        except Exception as exc:
            duration_ms = int((time.time() - start) * 1000)
            logger.error("README claim extraction failed: %s", exc)
            traces.append(
                NodeExecutionTrace(
                    node="claim_extractor",
                    status="FAILED",
                    duration_ms=duration_ms,
                    summary="Claim extraction failed.",
                    error=str(exc),
                )
            )
            return {
                "fatal_error": f"Claim extraction failed: {exc}",
                "traces": traces,
            }

    return claim_extractor_node
