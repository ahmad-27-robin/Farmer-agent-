import uuid
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    display_name: str = Field(min_length=1, max_length=120)
    tenant_name: str = Field(min_length=1, max_length=160)
    preferred_language: Literal["en", "ur"] = "en"
    preferred_units: Literal["metric", "imperial", "local"] = "local"

    @field_validator("display_name", "tenant_name")
    @classmethod
    def strip_required_names(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field cannot be blank")
        return normalized


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserSummary(BaseModel):
    id: uuid.UUID
    email: EmailStr
    display_name: str | None
    preferred_language: Literal["en", "ur"]
    preferred_units: Literal["metric", "imperial", "local"]


class TenantSummary(BaseModel):
    id: uuid.UUID
    name: str
    role: Literal["owner", "admin", "member"]


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["Bearer"] = "Bearer"
    expires_in: int
    user: UserSummary
    tenant: TenantSummary


class CurrentAccountResponse(BaseModel):
    user: UserSummary
    tenant: TenantSummary
