from datetime import datetime
from typing import Optional, List
from app.schemas.common import UTCDateTime
from pydantic import BaseModel, ConfigDict


class GitHubIssueDraftBase(BaseModel):
    title: str
    body: str
    labels: List[str] = []


class GitHubIssueDraftCreate(GitHubIssueDraftBase):
    pass


class GitHubIssueDraftResponse(GitHubIssueDraftBase):
    id: str
    review_id: str
    finding_id: Optional[str] = None
    kind: str = "ISSUE"
    published: bool
    github_issue_url: Optional[str] = None
    created_at: UTCDateTime
    published_at: Optional[UTCDateTime] = None

    model_config = ConfigDict(from_attributes=True)
