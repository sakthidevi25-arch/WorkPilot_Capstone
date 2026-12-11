from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ConversionFormat = Literal["docx", "xlsx", "pptx", "pdf"]


class ConversionOptions(BaseModel):
    """Deterministic options that change how content is carried across formats."""

    model_config = ConfigDict(extra="forbid")

    include_charts: bool = True
    include_notes: bool = True
    include_text: bool = True
    detect_tables: bool = True
    page_numbers: bool = True


class ConversionFormatInfo(BaseModel):
    id: ConversionFormat
    label: str
    extension: str
    mime_type: str


class ConversionSupport(BaseModel):
    source: ConversionFormat
    target: ConversionFormat
    label: str
    description: str


class SupportedConversionsResponse(BaseModel):
    formats: list[ConversionFormatInfo] = Field(default_factory=list)
    conversions: list[ConversionSupport] = Field(default_factory=list)
    max_upload_mb: int
    max_output_mb: int
    retention_hours: int


class ConvertResponse(BaseModel):
    job_id: str
    file_id: str
    status: Literal["completed"] = "completed"
    output_filename: str
    source_filename: str
    source_format: ConversionFormat
    target_format: ConversionFormat
    size_bytes: int
    summary: str
    warnings: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)
    download_url: str
    created_at: str


class ConversionStatusResponse(BaseModel):
    job_id: str
    status: Literal["completed", "not_found"] = "completed"
    file_id: str | None = None
    output_filename: str | None = None
    target_format: ConversionFormat | None = None
    size_bytes: int | None = None
    summary: str | None = None
    warnings: list[str] = Field(default_factory=list)
    created_at: str | None = None


class ConvertFileInput(BaseModel):
    """Tool-registry input used when a conversion is requested through the agent layer."""

    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1, max_length=40_000_000)
    target_format: ConversionFormat
    source_format: ConversionFormat | None = None
    options: ConversionOptions = Field(default_factory=ConversionOptions)
    instructions: str | None = Field(default=None, max_length=1_000)

    @field_validator("filename")
    @classmethod
    def filename_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Filename cannot be blank.")
        return value.strip()


class ConvertFileOutput(BaseModel):
    job_id: str
    file_id: str
    output_filename: str
    source_format: ConversionFormat
    target_format: ConversionFormat
    size_bytes: int
    summary: str
    warnings: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)
    download_url: str
