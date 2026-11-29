from pathlib import Path
from typing import Optional
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.agents.nodes.repo_analyzer import analyze_repository
from app.schemas.agent import RepositoryInventory
from app.services.github_service import GitHubService, GitHubServiceError
import tempfile
import shutil

router = APIRouter()


class RepositoryAnalyzeRequest(BaseModel):
    repo_path: Optional[str] = None
    repo_url: Optional[str] = None


@router.post("/analyze", response_model=RepositoryInventory)
async def analyze_repo_endpoint(payload: RepositoryAnalyzeRequest):
    """
    Standalone inventory analysis endpoint:
    Scans repository files and manifests, detects language, framework, build system,
    README files, and BOM files without running full agent review.
    """
    target_path = payload.repo_path
    temp_dir = None

    if not target_path and payload.repo_url:
        if payload.repo_url.startswith(("http://", "https://")):
            gh_service = GitHubService()
            try:
                temp_dir = tempfile.mkdtemp(prefix="partspilot_repo_")
                cloned = gh_service.clone_repository(
                    repo_url=payload.repo_url,
                    destination_dir=Path(temp_dir),
                )
                target_path = str(cloned)
            except GitHubServiceError as exc:
                if temp_dir and Path(temp_dir).exists():
                    shutil.rmtree(temp_dir, ignore_errors=True)
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"GitHub clone failed: {exc}",
                )
        else:
            target_path = payload.repo_url

    if not target_path:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Either 'repo_path' or 'repo_url' must be specified.",
        )

    path_obj = Path(target_path)
    if not path_obj.exists() or not path_obj.is_dir():
        if temp_dir and Path(temp_dir).exists():
            shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository directory '{target_path}' does not exist.",
        )

    try:
        inventory, _readme_text, _readme_file = analyze_repository(path_obj)
        return inventory
    finally:
        if temp_dir and Path(temp_dir).exists():
            shutil.rmtree(temp_dir, ignore_errors=True)
