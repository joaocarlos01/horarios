"""Segurança da API: hash de passwords (bcrypt) e tokens JWT.

Login simples de administrador. O segredo do JWT vem de ``JWT_SECRET`` (env).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_ALGORITHM = "HS256"
_TOKEN_HOURS = 12


def _secret() -> str:
    return os.environ.get("JWT_SECRET", "dev-secret-muda-isto-em-producao")


@dataclass(frozen=True)
class TokenData:
    username: str
    role: str


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def create_token(username: str, role: str) -> str:
    payload = {
        "sub": username,
        "role": role,
        "exp": datetime.now(tz=UTC) + timedelta(hours=_TOKEN_HOURS),
    }
    return jwt.encode(payload, _secret(), algorithm=_ALGORITHM)


def decode_token(token: str) -> TokenData:
    payload = jwt.decode(token, _secret(), algorithms=[_ALGORITHM])
    return TokenData(username=str(payload["sub"]), role=str(payload.get("role", "admin")))


_bearer = HTTPBearer()


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(_bearer)],
) -> TokenData:
    """Dependency de proteção: valida o token JWT do cabeçalho Authorization."""
    try:
        return decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Token inválido ou expirado.") from exc
