"""Schemas Pydantic de entrada e saída (nomes de campo no estilo do OpenAPI inicial)."""

from typing import Literal

from pydantic import BaseModel, Field


class Health(BaseModel):
    status: Literal["ok"]
    version: str


class LoginRequest(BaseModel):
    # E-mail (se contém "@") ou matrícula.
    login: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=6)


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    registration: str
    profile_id: int
    profile_name: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserOut
