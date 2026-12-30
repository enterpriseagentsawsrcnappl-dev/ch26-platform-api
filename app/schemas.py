"""Request and response models. They generate the OpenAPI 3.1 document served at /openapi.json.

Input models forbid unknown fields, so a body cannot set tenant_id, owner or roles outside the
documented fields. Tenant scope always comes from the verified token.
"""

import json
import re
from datetime import datetime
from typing import Any, Generic, Literal, TypeVar
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from app.security import ALL_PERMISSIONS, CLASSIFICATIONS

AgentStatus = Literal["draft", "active", "disabled"]
AgentFramework = Literal["langgraph", "strands", "custom"]
ToolRisk = Literal["read_only", "side_effect", "high_impact"]
SourceKind = Literal["file", "url", "database", "api"]
SourceStatus = Literal["pending", "indexed", "failed", "disabled"]
RunStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
Classification = Literal["public", "internal", "confidential", "restricted"]
Role = Literal["platform_admin", "agent_developer", "security_admin", "business_user", "sre"]

NAME_PATTERN = r"^[a-z][a-z0-9-]{2,62}$"
TOOL_NAME_PATTERN = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$"
USERNAME_PATTERN = r"^[a-z][a-z0-9._-]{2,31}$"
EMAIL_PATTERN = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
VERSION_PATTERN = r"^\d+\.\d+\.\d+$"
COLLECTION_PATTERN = r"^[A-Za-z0-9 _-]{1,80}$"
MAX_JSON_BYTES = 8192


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _json_size(value: Any) -> int:
    return len(json.dumps(value, default=str))


def _no_null_fields(model: BaseModel) -> None:
    for field in model.model_fields_set:
        if getattr(model, field) is None:
            raise ValueError(f"{field} cannot be null")


def check_uri(uri: str) -> str:
    """Reject URIs that embed credentials. Secrets belong in the secret store, never in a record."""
    parts = urlsplit(uri)
    if parts.username or parts.password:
        raise ValueError("uri must not contain credentials")
    return uri


# ---- health and identity ---------------------------------------------------------
class HealthOut(BaseModel):
    status: Literal["ok"] = Field(description="Process is running.")


class ReadyOut(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, str]


class LoginIn(_Strict):
    username: str = Field(min_length=1, max_length=64, examples=["alice"])
    password: SecretStr = Field(min_length=1, max_length=256)


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Seconds until the token expires.")


class MeOut(BaseModel):
    user_id: str
    username: str
    tenant_id: str
    roles: list[str]
    permissions: list[str]
    clearance: list[str]


class ErrorOut(BaseModel):
    code: str = Field(examples=["NOT_FOUND"])
    message: str
    details: Any | None = None


# ---- agents ----------------------------------------------------------------------
class AgentIn(_Strict):
    name: str = Field(pattern=NAME_PATTERN, examples=["research-assistant"])
    description: str = Field(default="", max_length=500)
    framework: AgentFramework
    status: AgentStatus = "draft"
    configuration: dict[str, Any] = Field(default_factory=dict)

    @field_validator("configuration")
    @classmethod
    def _size(cls, value: dict[str, Any]) -> dict[str, Any]:
        if _json_size(value) > MAX_JSON_BYTES:
            raise ValueError("configuration is larger than 8 KiB")
        return value


class AgentPatch(_Strict):
    name: str | None = Field(default=None, pattern=NAME_PATTERN)
    description: str | None = Field(default=None, max_length=500)
    status: AgentStatus | None = None
    configuration: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _check(self) -> "AgentPatch":
        if not self.model_fields_set:
            raise ValueError("send at least one field to change")
        _no_null_fields(self)
        if self.configuration is not None and _json_size(self.configuration) > MAX_JSON_BYTES:
            raise ValueError("configuration is larger than 8 KiB")
        return self


class AgentOut(BaseModel):
    id: str
    name: str
    description: str
    framework: AgentFramework
    status: AgentStatus
    version: int
    configuration: dict[str, Any]
    created_at: datetime
    updated_at: datetime


# ---- tools -----------------------------------------------------------------------
def _check_permissions(values: list[str]) -> list[str]:
    unknown = sorted(set(values) - ALL_PERMISSIONS)
    if unknown:
        raise ValueError(f"unknown permissions: {', '.join(unknown)}")
    return values


class ToolIn(_Strict):
    name: str = Field(pattern=TOOL_NAME_PATTERN, examples=["knowledge.search"])
    version: str = Field(default="1.0.0", pattern=VERSION_PATTERN)
    description: str = Field(default="", max_length=500)
    risk: ToolRisk
    enabled: bool = True
    required_permissions: list[str] = Field(default_factory=list, max_length=10)
    timeout_ms: int = Field(default=5000, ge=100, le=60000)

    @field_validator("required_permissions")
    @classmethod
    def _perms(cls, values: list[str]) -> list[str]:
        return _check_permissions(values)


class ToolPatch(_Strict):
    name: str | None = Field(default=None, pattern=TOOL_NAME_PATTERN)
    version: str | None = Field(default=None, pattern=VERSION_PATTERN)
    description: str | None = Field(default=None, max_length=500)
    risk: ToolRisk | None = None
    enabled: bool | None = None
    required_permissions: list[str] | None = Field(default=None, max_length=10)
    timeout_ms: int | None = Field(default=None, ge=100, le=60000)

    @field_validator("required_permissions")
    @classmethod
    def _perms(cls, values: list[str] | None) -> list[str] | None:
        return None if values is None else _check_permissions(values)

    @model_validator(mode="after")
    def _check(self) -> "ToolPatch":
        if not self.model_fields_set:
            raise ValueError("send at least one field to change")
        _no_null_fields(self)
        return self


class ToolOut(BaseModel):
    id: str
    name: str
    version: str
    description: str
    risk: ToolRisk
    enabled: bool
    required_permissions: list[str]
    timeout_ms: int
    created_at: datetime
    updated_at: datetime


# ---- knowledge sources -------------------------------------------------------------
class KnowledgeSourceIn(_Strict):
    name: str = Field(pattern=NAME_PATTERN)
    kind: SourceKind
    uri: str = Field(min_length=1, max_length=500, examples=["https://example.com/faq"])
    classification: Classification
    collection: str = Field(pattern=COLLECTION_PATTERN)
    embedding_model: str = Field(default="unset", max_length=80)

    @model_validator(mode="after")
    def _check(self) -> "KnowledgeSourceIn":
        check_uri(self.uri)
        if self.kind in ("url", "api") and urlsplit(self.uri).scheme != "https":
            raise ValueError("url and api sources must use https")
        return self


class KnowledgeSourcePatch(_Strict):
    name: str | None = Field(default=None, pattern=NAME_PATTERN)
    uri: str | None = Field(default=None, min_length=1, max_length=500)
    classification: Classification | None = None
    collection: str | None = Field(default=None, pattern=COLLECTION_PATTERN)
    embedding_model: str | None = Field(default=None, max_length=80)
    status: SourceStatus | None = None

    @model_validator(mode="after")
    def _check(self) -> "KnowledgeSourcePatch":
        if not self.model_fields_set:
            raise ValueError("send at least one field to change")
        _no_null_fields(self)
        if self.uri is not None:
            check_uri(self.uri)
        return self


class KnowledgeSourceOut(BaseModel):
    id: str
    name: str
    kind: SourceKind
    uri: str
    classification: Classification
    collection: str
    embedding_model: str
    status: SourceStatus
    created_at: datetime
    updated_at: datetime


# ---- runs ------------------------------------------------------------------------
class RunIn(_Strict):
    input: dict[str, Any] = Field(default_factory=dict, description="Inputs for the agent. Masked before storage.")

    @field_validator("input")
    @classmethod
    def _size(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(value) > 50 or _json_size(value) > MAX_JSON_BYTES:
            raise ValueError("input is larger than 50 fields or 8 KiB")
        return value


class RunPatch(_Strict):
    status: Literal["cancelled"] = Field(description="Only cancellation is allowed through PATCH.")


class RunOut(BaseModel):
    id: str
    agent_id: str
    status: RunStatus
    input: dict[str, Any]
    output: dict[str, Any] | None
    error_code: str | None
    created_by: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ---- users -----------------------------------------------------------------------
class UserIn(_Strict):
    username: str = Field(pattern=USERNAME_PATTERN, examples=["dana.dev"])
    display_name: str = Field(min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL_PATTERN)
    roles: list[Role] = Field(min_length=1, max_length=5)
    password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("password")
    @classmethod
    def _strength(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not (re.search(r"[A-Za-z]", raw) and re.search(r"\d", raw)):
            raise ValueError("password must contain a letter and a digit")
        return value


class UserPatch(_Strict):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL_PATTERN)
    roles: list[Role] | None = Field(default=None, min_length=1, max_length=5)
    password: SecretStr | None = Field(default=None, min_length=12, max_length=128)

    @model_validator(mode="after")
    def _check(self) -> "UserPatch":
        if not self.model_fields_set:
            raise ValueError("send at least one field to change")
        _no_null_fields(self)
        return self


class UserOut(BaseModel):
    id: str
    username: str
    display_name: str
    email: str | None = Field(description="Masked: only the first letter and the domain are shown.")
    roles: list[str]
    created_at: datetime
    updated_at: datetime


# ---- pagination ------------------------------------------------------------------
T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None = Field(default=None, description="Pass back unchanged as `cursor`. Null on the last page.")


AgentPage = Page[AgentOut]
ToolPage = Page[ToolOut]
KnowledgeSourcePage = Page[KnowledgeSourceOut]
RunPage = Page[RunOut]
UserPage = Page[UserOut]
