"""Checks that GITHUB_TOKEN can open issues on a repository, WITHOUT posting anything.
Usage: make check-github REPO=owner/repo"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.config import settings  # noqa: E402

if len(sys.argv) < 2 or "/" not in sys.argv[1]:
    sys.exit("Usage: make check-github REPO=owner/repo")
if not settings.GITHUB_TOKEN:
    sys.exit("✗ GITHUB_TOKEN is empty in .env")

from github import Auth, Github, GithubException  # noqa: E402

gh = Github(auth=Auth.Token(settings.GITHUB_TOKEN), timeout=30)
try:
    user = gh.get_user().login
    print(f"✓ Token works (signed in as {user})")
    repo = gh.get_repo(sys.argv[1])
    print(f"✓ Can see {repo.full_name}")
    if not repo.has_issues:
        sys.exit(f"✗ Issues are turned off on {repo.full_name} (Settings → General → Features → Issues)")
    perms = repo.permissions
    if perms and (perms.push or perms.triage or perms.maintain or perms.admin):
        print("✓ Token has permission to create issues there. Publishing from PartsPilot will work.")
    else:
        print("! You don't have write/triage access. On public repos anyone can open issues, so it should still work,")
        print("  but a fine-grained token also needs 'Issues: Read and write' for this repository.")
    print("Nothing was posted.")
except GithubException as e:
    sys.exit(f"✗ GitHub said {e.status}: {(e.data or {}).get('message') if isinstance(e.data, dict) else e}")
