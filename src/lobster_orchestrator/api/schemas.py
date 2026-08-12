from typing import Any

from pydantic import BaseModel, Field


class CommandRequest(BaseModel):
    text: str = Field(..., min_length=1)
    requested_by: str = Field(..., min_length=1)
    user_id: str | None = None
    channels: list[str] = Field(default_factory=list)
    require_approval: bool = True


class ApprovalRequestBody(BaseModel):
    approved_by: str = Field(..., min_length=1)


class UserIdentityLinkRequest(BaseModel):
    platform: str = Field(..., min_length=1)
    external_user_id: str = Field(..., min_length=1)
    user_id: str = Field(..., min_length=1)
    display_name: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class UserAccessUpdateRequest(BaseModel):
    platform_scopes: list[str] = Field(default_factory=list)
    action_scopes: list[str] = Field(default_factory=list)
    can_execute: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)
