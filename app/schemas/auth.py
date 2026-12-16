import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models.profile import UserRole


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120, examples=["Jane Doe"])
    email: EmailStr = Field(examples=["jane@example.com"])
    role: UserRole = Field(default=UserRole.CUSTOMER, description="CUSTOMER | STAFF | ADMIN")
    password: str = Field(min_length=6, max_length=72)
    confirm_password: str | None = Field(default=None, description="Optional; must match password if sent")

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise ValueError("Full name must be at least 2 characters")
        return value

    @field_validator("password")
    @classmethod
    def fits_bcrypt(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password is too long")
        return value

    @model_validator(mode="after")
    def passwords_match(self):
        if self.confirm_password is not None and self.confirm_password != self.password:
            raise ValueError("Passwords do not match")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class GoogleAuthRequest(BaseModel):
    id_token: str = Field(min_length=10, description="The 'credential' returned by Google Sign-In")
    role: UserRole = Field(
        default=UserRole.CUSTOMER, description="Used only when this Google account signs up for the first time"
    )


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: EmailStr
    role: UserRole
    phone: str | None = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut

class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: EmailStr
    role: UserRole
    phone: str | None = None
    organisation_id: uuid.UUID | None = None  # organisation a STAFF/ADMIN works in; None for customers
    created_at: datetime