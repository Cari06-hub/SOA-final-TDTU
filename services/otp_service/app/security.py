"""Xác thực người dùng bằng JWT (Unit 18 - JWT Authentication with FastAPI).

Auth Service (PHP) là nơi DUY NHẤT kiểm tra mật khẩu và phát hành token HS256. Service này chỉ
kiểm tra chữ ký bằng secret dùng chung, nên không phải gọi lại Auth cho mỗi request (stateless).

  get_current_user   -> 401 nếu thiếu token, token sai chữ ký, sai issuer hoặc đã hết hạn
  get_current_admin  -> dùng lại get_current_user, thêm kiểm tra claim role == "ADMIN", sai thì 403
"""
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import ExpiredSignatureError, JWTError, jwt
from pydantic import BaseModel

from . import config
from .errors import ApiError

bearer_scheme = HTTPBearer(auto_error=False, description="Access token lấy từ POST /api/v1/auth/login")

_UNAUTHORIZED = {"WWW-Authenticate": "Bearer"}


class CurrentUser(BaseModel):
    id: int
    username: str
    role: str
    email: str | None = None


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, config.JWT_SECRET, algorithms=[config.JWT_ALGORITHM], issuer=config.JWT_ISSUER,
                          options={"verify_sub": False})  # claim sub của Auth Service là số nguyên
    except ExpiredSignatureError:
        raise ApiError(401, "TOKEN_EXPIRED", "Phiên đăng nhập đã hết hạn", headers=_UNAUTHORIZED)
    except JWTError:
        raise ApiError(401, "INVALID_TOKEN", "Token không hợp lệ", headers=_UNAUTHORIZED)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> CurrentUser:
    if credentials is None:
        raise ApiError(401, "UNAUTHORIZED", "Cần đăng nhập để sử dụng chức năng này", headers=_UNAUTHORIZED)
    claims = decode_token(credentials.credentials)
    try:
        return CurrentUser(id=int(claims["sub"]), username=claims["username"], role=claims.get("role", "USER"),
                           email=claims.get("email"))
    except (KeyError, TypeError, ValueError):
        raise ApiError(401, "INVALID_TOKEN", "Token không hợp lệ", headers=_UNAUTHORIZED)


def get_current_admin(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    if user.role != "ADMIN":
        raise ApiError(403, "FORBIDDEN", "Chỉ quản trị viên được phép thực hiện")
    return user
