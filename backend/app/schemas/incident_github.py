from pydantic import BaseModel, Field


class IncidentGitHubImportRequest(BaseModel):
    repository_url: str = Field(min_length=20, max_length=500)
    branch: str = Field(default="main", min_length=1, max_length=120)
    path: str = Field(default="", max_length=1024)
