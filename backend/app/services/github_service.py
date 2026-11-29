import logging
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from pydantic import BaseModel, HttpUrl

from app.config import settings

logger = logging.getLogger("partspilot.github_service")

GITHUB_URL_PATTERN = re.compile(
    r"^https?://github\.com/([a-zA-Z0-9_\-\.]+)/([a-zA-Z0-9_\-\.]+?)(?:\.git)?/?$"
)


class GitHubRepoInfo(BaseModel):
    owner: str
    repo: str
    full_name: str
    description: Optional[str] = None
    default_branch: str = "main"
    stars_count: int = 0
    forks_count: int = 0
    is_private: bool = False
    html_url: str


class PublishedIssueResult(BaseModel):
    issue_id: int
    issue_number: int
    html_url: str
    title: str
    state: str


class GitHubServiceError(Exception):
    """Raised for GitHub API errors or invalid repositories."""


class GitHubService:
    """
    Manages GitHub repository validation, cloning into isolated sandboxes,
    and publishing authorized issue drafts via GitHub REST API.
    """

    def __init__(self, token: Optional[str] = None):
        self._token = token or settings.GITHUB_TOKEN

    @classmethod
    def parse_github_url(cls, url: str) -> Tuple[str, str]:
        """
        Parses owner and repository name from a GitHub URL.
        Raises ValueError if invalid.
        """
        clean_url = str(url).strip()
        match = GITHUB_URL_PATTERN.match(clean_url)
        if not match:
            raise ValueError(
                f"Invalid GitHub repository URL: '{url}'. Expected format: 'https://github.com/owner/repo'."
            )
        owner, repo = match.groups()
        return owner, repo

    def _get_headers(self) -> Dict[str, str]:
        headers = {
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "PartsPilot-Reviewer/1.0",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    async def get_repo_info(self, repo_url: str) -> GitHubRepoInfo:
        owner, repo = self.parse_github_url(repo_url)
        api_url = f"https://api.github.com/repos/{owner}/{repo}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                response = await client.get(api_url, headers=self._get_headers())
                if response.status_code == 404:
                    raise GitHubServiceError(
                        f"Repository '{owner}/{repo}' not found on GitHub. Check URL or verify private repo token."
                    )
                if response.status_code == 401:
                    raise GitHubServiceError("Invalid or expired GitHub authentication token.")
                if response.status_code == 403:
                    limit_remaining = response.headers.get("x-ratelimit-remaining")
                    if limit_remaining == "0":
                        raise GitHubServiceError("GitHub API rate limit exceeded. Configure GITHUB_TOKEN to increase limits.")
                    raise GitHubServiceError("GitHub API permission denied.")

                response.raise_for_status()
                data = response.json()

                return GitHubRepoInfo(
                    owner=data["owner"]["login"],
                    repo=data["name"],
                    full_name=data["full_name"],
                    description=data.get("description"),
                    default_branch=data.get("default_branch", "main"),
                    stars_count=data.get("stargazers_count", 0),
                    forks_count=data.get("forks_count", 0),
                    is_private=data.get("private", False),
                    html_url=data.get("html_url", repo_url),
                )
            except httpx.HTTPError as exc:
                raise GitHubServiceError(f"Network error querying GitHub API: {exc}") from exc

    def clone_repository(
        self,
        repo_url: str,
        destination_dir: Path,
        depth: int = 1,
        branch: Optional[str] = None,
    ) -> Path:
        """
        Clones repository safely using git CLI with strict depth limit and no host script execution.
        """
        destination_dir = Path(destination_dir).resolve()
        if destination_dir.exists():
            shutil.rmtree(destination_dir)
        destination_dir.mkdir(parents=True, exist_ok=True)

        owner, repo = self.parse_github_url(repo_url)
        clone_url = repo_url
        if self._token:
            # Embed token securely for private repository clone
            clone_url = f"https://x-access-token:{self._token}@github.com/{owner}/{repo}.git"

        cmd = [
            "git",
            "clone",
            "--depth",
            str(depth),
            "--single-branch",
        ]
        if branch:
            cmd.extend(["--branch", branch])
        cmd.extend([clone_url, str(destination_dir)])

        env = os.environ.copy()
        # Prevent git interactive prompts
        env["GIT_TERMINAL_PROMPT"] = "0"

        try:
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=90,
                env=env,
                check=False,
            )
            if res.returncode != 0:
                # Sanitize token from stderr if present
                sanitized_err = res.stderr.replace(str(self._token), "[REDACTED]") if self._token else res.stderr
                raise GitHubServiceError(f"Git clone failed: {sanitized_err.strip()}")
            return destination_dir
        except subprocess.TimeoutExpired as exc:
            raise GitHubServiceError("Git clone timed out after 90 seconds.") from exc
        except Exception as exc:
            raise GitHubServiceError(f"Failed to clone repository: {exc}") from exc

    async def publish_issue(
        self,
        repo_url: str,
        title: str,
        body: str,
        labels: Optional[List[str]] = None,
    ) -> PublishedIssueResult:
        """
        Publishes an approved issue draft to GitHub.
        Requires GITHUB_TOKEN to be configured.
        """
        if not self._token:
            raise GitHubServiceError(
                "GITHUB_TOKEN is not configured in environment or .env. "
                "Cannot publish issues to GitHub without an authenticated personal access token with 'repo' or 'issues:write' scope."
            )

        owner, repo = self.parse_github_url(repo_url)
        api_url = f"https://api.github.com/repos/{owner}/{repo}/issues"

        payload = {
            "title": title,
            "body": body,
            "labels": labels or ["partspilot"],
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                # Duplicate issue prevention: Check for an existing open issue with identical title
                try:
                    existing_resp = await client.get(
                        api_url,
                        params={"state": "open", "per_page": 50},
                        headers=self._get_headers(),
                    )
                    if existing_resp.status_code == 200:
                        for existing_issue in existing_resp.json():
                            if existing_issue.get("title", "").strip().lower() == title.strip().lower():
                                logger.info("Matching open issue found on GitHub: #%s", existing_issue.get("number"))
                                return PublishedIssueResult(
                                    issue_id=existing_issue["id"],
                                    issue_number=existing_issue["number"],
                                    html_url=existing_issue["html_url"],
                                    title=existing_issue["title"],
                                    state=existing_issue["state"],
                                )
                except Exception as check_exc:
                    logger.debug("Duplicate issue check skipped: %s", check_exc)

                response = await client.post(
                    api_url,
                    json=payload,
                    headers=self._get_headers(),
                )
                if response.status_code == 404:
                    raise GitHubServiceError(
                        f"Repository '{owner}/{repo}' not found or token lacks issue creation permissions."
                    )
                if response.status_code == 403:
                    raise GitHubServiceError(
                        "GitHub permission denied: token lacks 'issues:write' scope for this repository."
                    )
                response.raise_for_status()
                data = response.json()

                return PublishedIssueResult(
                    issue_id=data["id"],
                    issue_number=data["number"],
                    html_url=data["html_url"],
                    title=data["title"],
                    state=data["state"],
                )
            except httpx.HTTPStatusError as exc:
                raise GitHubServiceError(
                    f"GitHub API error {exc.response.status_code}: {exc.response.text}"
                ) from exc
            except httpx.HTTPError as exc:
                raise GitHubServiceError(f"Network error communicating with GitHub: {exc}") from exc
