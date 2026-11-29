from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict


class GitHubIssueDraftBase(BaseModel):
    title: str
    body: str
    labels: List[str] = []


class GitHubIssueDraftCreate(GitHubIssueDraftBase):
    pass


class GitHubIssueDraftUpdate(BaseModel):
    title: Optional[str] = None
    body: Optional[str] = None
    labels: Optional[List[str]] = None


class GitHubIssueDraftResponse(GitHubIssueDraftBase):
    id: str
    review_id: str
    published: bool
    github_issue_url: Optional[str] = None
    created_at: datetime
    published_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
