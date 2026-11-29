import pytest
import httpx
from unittest.mock import AsyncMock, patch, MagicMock
from app.services.github_service import GitHubService, GitHubServiceError, GitHubRepoInfo, PublishedIssueResult


def test_parse_github_url_valid():
    owner, repo = GitHubService.parse_github_url("https://github.com/looplab/partspilot")
    assert owner == "looplab"
    assert repo == "partspilot"

    owner2, repo2 = GitHubService.parse_github_url("https://github.com/torvalds/linux.git")
    assert owner2 == "torvalds"
    assert repo2 == "linux"


def test_parse_github_url_invalid():
    with pytest.raises(ValueError):
        GitHubService.parse_github_url("https://gitlab.com/owner/repo")

    with pytest.raises(ValueError):
        GitHubService.parse_github_url("not-a-url")


@pytest.mark.asyncio
async def test_get_repo_info_success():
    service = GitHubService(token="ghp_mock_token")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "owner": {"login": "looplab"},
        "name": "partspilot",
        "full_name": "looplab/partspilot",
        "description": "Agentic AI System",
        "default_branch": "main",
        "stargazers_count": 42,
        "forks_count": 5,
        "private": False,
        "html_url": "https://github.com/looplab/partspilot",
    }
    mock_resp.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        info = await service.get_repo_info("https://github.com/looplab/partspilot")

        assert isinstance(info, GitHubRepoInfo)
        assert info.owner == "looplab"
        assert info.repo == "partspilot"
        assert info.stars_count == 42


@pytest.mark.asyncio
async def test_publish_issue_success():
    service = GitHubService(token="ghp_mock_token")

    mock_resp = MagicMock()
    mock_resp.status_code = 201
    mock_resp.json.return_value = {
        "id": 1001,
        "number": 12,
        "html_url": "https://github.com/looplab/partspilot/issues/12",
        "title": "BOM Pin Mismatch",
        "state": "open",
    }
    mock_resp.raise_for_status = MagicMock()

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_resp
        res = await service.publish_issue(
            repo_url="https://github.com/looplab/partspilot",
            title="BOM Pin Mismatch",
            body="Details on pin 5 vs 9.",
            labels=["partspilot", "bug"],
        )

        assert isinstance(res, PublishedIssueResult)
        assert res.issue_number == 12
        assert "issues/12" in res.html_url


@pytest.mark.asyncio
async def test_publish_issue_requires_token():
    service = GitHubService(token=None)
    # Clear any environment token for this check
    service._token = None
    with pytest.raises(GitHubServiceError) as exc_info:
        await service.publish_issue(
            repo_url="https://github.com/looplab/partspilot",
            title="Test",
            body="Test",
        )
    assert "GITHUB_TOKEN is not configured" in str(exc_info.value)
