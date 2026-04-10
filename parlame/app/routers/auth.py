from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select
from pydantic import BaseModel, Field, field_validator
from datetime import timedelta
import re


from app.db import get_session
from app.models.user import UserInDB
from app.core.security import create_access_token, hash_password, verify_password, decode_token
from app.core.config import settings

_USERNAME_RE = re.compile(r'^[a-zA-Z0-9_]{3,30}$')


######--------SCHEMAS----#############

class SignupRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=20)
    password: str = Field(..., min_length=8)
    main_lang: str

    @field_validator("username")
    @classmethod
    def username_valid(cls, v: str) -> str:
        if not _USERNAME_RE.match(v):
            raise ValueError("Username must be 3–20 characters: letters, numbers, underscores only.")
        return v.lower()

class LogInRequest(BaseModel):
    """indeitfier is username"""
    username: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str

class UserVerificationRequest(BaseModel):
    access_token: str
    token_type: str = "bearer"

###########----------------##################3333


router = APIRouter()


@router.post("/signup", response_model=TokenResponse, status_code=200)
async def signup(body: SignupRequest, db: AsyncSession = Depends(get_session)):
    # check that username is unique
    result = await db.execute(select(UserInDB).where(UserInDB.username == body.username))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Someone has taken this username")

    user = UserInDB(
        username = body.username,
        password = hash_password(body.password),
        main_lang= body.main_lang
    )

    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(subject=str(user.id), expires_delta=timedelta(hours=settings.ACCESS_TOKEN_EXPIRE_HOURS))
    return TokenResponse(access_token=token, user_id=str(user.id))



@router.post("/login", response_model=TokenResponse)
async def login(body: LogInRequest, db: AsyncSession = Depends(get_session)):
    username = body.username
    result = await db.execute(select(UserInDB).where(UserInDB.username == body.username))
    user: UserInDB | None = result.scalar_one_or_none()

    if not user or not verify_password(body.password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username/email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(subject=str(user.id), expires_delta=timedelta(hours=settings.ACCESS_TOKEN_EXPIRE_HOURS))
    return TokenResponse(access_token=token, user_id=str(user.id))


@router.post("/me")
async def user_identity(body: UserVerificationRequest, db: AsyncSession = Depends(get_session)):
    from jose import JWTError
    try:
        payload = decode_token(body.access_token)
        user_id: str = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    result = await db.execute(select(UserInDB).where(UserInDB.id == user_id))
    user: UserInDB | None = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    return {"id": user.id, "username": user.username, "main_lang": user.main_lang}
