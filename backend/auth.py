import os
import re
from datetime import datetime, timedelta, timezone

import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from pymongo.errors import DuplicateKeyError, PyMongoError
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from database import users_collection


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
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=os.getenv("AUTH_COOKIE_SECURE", "").lower() == "true",
        samesite="none",
    )


def _public_user(user):
    return {
        "id": str(user["_id"]),
        "name": user["name"],
        "email": user["email"],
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
        user_id = ObjectId(payload["sub"])
    except (KeyError, InvalidId):
        _clear_auth_cookie(response)
        return None

    try:
        user = await users_collection.find_one({"_id": user_id})
    except PyMongoError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MongoDB is unavailable; authentication is temporarily unavailable.",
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
async def register(request: RegisterRequest):
    email = str(request.email).strip().lower()

    try:
        await users_collection.create_index(
            "email_normalized",
            unique=True,
            sparse=True,
        )
        existing_user = await users_collection.find_one(
            {"email_normalized": email}
        )
        if not existing_user:
            existing_user = await users_collection.find_one(
                {
                    "email": {
                        "$regex": f"^{re.escape(email)}$",
                        "$options": "i",
                    }
                }
            )
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        user = {
            "name": request.name,
            "email": email,
            "email_normalized": email,
            "password_hash": PASSWORD_HASHER.hash(request.password),
            "created_at": datetime.now(timezone.utc),
        }
        result = await users_collection.insert_one(user)
        user["_id"] = result.inserted_id
    except DuplicateKeyError as err:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from err
    except PyMongoError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MongoDB is unavailable; registration is temporarily unavailable.",
        ) from err

    return _public_user(user)


@router.post("/login", response_model=UserResponse)
async def login(request: LoginRequest, response: Response):
    email = str(request.email).strip().lower()

    try:
        user = await users_collection.find_one({"email_normalized": email})
    except PyMongoError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MongoDB is unavailable; authentication is temporarily unavailable.",
        ) from err

    try:
        password_matches = bool(user) and PASSWORD_HASHER.verify(
            request.password,
            user.get("password_hash", ""),
        )
    except UnknownHashError:
        password_matches = False

    if not password_matches:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    lifetime = _token_lifetime()
    access_token = _create_access_token(user["_id"], lifetime)
    response.set_cookie(
        key=COOKIE_NAME,
        value=access_token,
        max_age=lifetime * 60,
        httponly=True,
        secure=_cookie_secure(),
        samesite="none",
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
