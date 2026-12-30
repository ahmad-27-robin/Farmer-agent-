from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class VisionCandidate(BaseModel):
    label: str
    score: float = Field(ge=0, le=1)


class VisionPrediction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "screened",
        "uncertain_crop",
        "uncertain_condition",
        "unsupported_crop",
    ]
    crop_label: str | None
    crop_confidence: float | None = Field(default=None, ge=0, le=1)
    crop_candidates: list[VisionCandidate] = Field(default_factory=list, max_length=3)
    condition_candidates: list[VisionCandidate] = Field(default_factory=list, max_length=3)
    crop_detector: Literal["original", "new"] | None = None
    crop_model_used: str | None = None
    model_repository: str
    model_revision: str
    message: str
    inference_ms: int = Field(ge=0)
