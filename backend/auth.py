import os
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from database import User, get_db


router = APIRouter()
COOKIE_NAME = "smartbite_access_token"
PASSWORD_HASHER = PasswordHash.recommended()


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value):
        name = value.strip()
        if not name:
            raise ValueError("Name is required.")
        return name

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    id: str
    name: str
    email: EmailStr


def _jwt_secret():
    secret = os.getenv("JWT_SECRET", "")
    if len(secret) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured. Set a JWT_SECRET of at least 32 characters.",
        )
    return secret


def _cookie_secure():
    value = os.getenv("AUTH_COOKIE_SECURE", "").lower()
    if value not in {"true", "false"}:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured. Set AUTH_COOKIE_SECURE to true or false.",
        )
    return value == "true"


def _cookie_samesite(secure: bool):
    return "none" if secure else "lax"


def _token_lifetime():
    value = os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "60")
    try:
        minutes = int(value)
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be a positive integer.",
        ) from err
    if minutes < 1:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be a positive integer.",
        )
    return minutes


def _clear_auth_cookie(response: Response):
    secure = os.getenv("AUTH_COOKIE_SECURE", "").lower() == "true"
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=secure,
        samesite=_cookie_samesite(secure),
    )


def _public_user(user: User):
    return {
        "id": str(user.id),
        "name": user.name,
        "email": user.email,
    }


def _create_access_token(user_id, lifetime_minutes):
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(user_id),
            "iat": now,
            "exp": now + timedelta(minutes=lifetime_minutes),
        },
        _jwt_secret(),
        algorithm="HS256",
    )


async def _current_user(
    response: Response,
    token: str | None = Cookie(default=None, alias=COOKIE_NAME),
    session: AsyncSession = Depends(get_db),
):
    if not token:
        return None

    try:
        payload = jwt.decode(
            token,
            _jwt_secret(),
            algorithms=["HS256"],
            options={"require": ["exp", "sub"]},
        )
    except jwt.InvalidTokenError:
        _clear_auth_cookie(response)
        return None

    try:
        user_id = UUID(payload["sub"])
    except (KeyError, TypeError, ValueError):
        _clear_auth_cookie(response)
        return None

    try:
        user = await session.get(User, user_id)
    except SQLAlchemyError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PostgreSQL is unavailable; authentication is temporarily unavailable.",
        ) from err

    if not user:
        _clear_auth_cookie(response)
        return None
    return user


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    request: RegisterRequest,
    session: AsyncSession = Depends(get_db),
):
    email = str(request.email).strip().lower()

    try:
        existing_user = await session.scalar(
            select(User).where(User.email == email)
        )
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        user = User(
            id=uuid4(),
            name=request.name,
            email=email,
            password_hash=PASSWORD_HASHER.hash(request.password),
        )
        session.add(user)
        await session.commit()
    except IntegrityError as err:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from err
    except SQLAlchemyError as err:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PostgreSQL is unavailable; registration is temporarily unavailable.",
        ) from err

    return _public_user(user)


@router.post("/login", response_model=UserResponse)
async def login(
    request: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_db),
):
    email = str(request.email).strip().lower()

    try:
        user = await session.scalar(select(User).where(User.email == email))
    except SQLAlchemyError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PostgreSQL is unavailable; authentication is temporarily unavailable.",
        ) from err

    try:
        password_matches = bool(user) and PASSWORD_HASHER.verify(
            request.password,
            user.password_hash,
        )
    except UnknownHashError:
        password_matches = False

    if not password_matches:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    lifetime = _token_lifetime()
    access_token = _create_access_token(user.id, lifetime)
    secure = _cookie_secure()
    response.set_cookie(
        key=COOKIE_NAME,
        value=access_token,
        max_age=lifetime * 60,
        httponly=True,
        secure=secure,
        samesite=_cookie_samesite(secure),
        path="/",
    )
    return _public_user(user)


@router.get(
    "/me",
    response_model=None,
    responses={401: {"description": "Missing, invalid, or expired session."}},
)
async def get_me(response: Response, user=Depends(_current_user)):
    if user is None:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return {"detail": "Not authenticated."}
    return _public_user(user)


@router.post("/logout")
async def logout(response: Response):
    _clear_auth_cookie(response)
    return {"message": "Logged out."}
