from pydantic import BaseModel, Field, field_validator


class ExportDocxRequest(BaseModel):
    markdown: str = Field(min_length=1, max_length=2_000_000)
    title: str | None = Field(default=None, max_length=200)
    filename: str | None = Field(default=None, max_length=255)

    @field_validator("title", "filename")
    @classmethod
    def trim(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed or None
