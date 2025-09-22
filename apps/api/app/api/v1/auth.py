from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel
from datetime import datetime, timezone
from typing import Optional

from app.db.session import get_db
from app.db.models import User
from app.core.security import verify_password, create_access_token
from app.core.settings import settings
from app.core.audit import audit
router = APIRouter(prefix="/v1/auth", tags=["auth"])
security = HTTPBearer()


# Pydantic Models
class LoginRequest(BaseModel):
    username: str
    password: str


class UserResponse(BaseModel):
    id: int
    username: str
    role: str
    first_name: str
    last_name: str
    full_name: str  # Computed property
    email: Optional[str]  # Make email optional
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds
    user: UserResponse




@router.post("/login", response_model=LoginResponse)
async def login(request: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate user and return JWT token."""
    
    # Normalize username input (trim & case-insensitive lookup)
    normalized_username = request.username.strip().lower()

    # Find user by username (case-insensitive)
    user = (
        db.query(User)
        .filter(func.lower(User.username) == normalized_username)
        .first()
    )
    
    if not user or not user.is_active:
        # Log failed login
        audit(
            db,
            "login_failed",
            meta={
                "username": normalized_username,
                "reason": "user_not_found_or_inactive",
            },
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="نام کاربری یا رمز عبور اشتباه است"
        )
    
    # Verify password
    if not verify_password(request.password, user.password_hash):
        # Log failed login
        audit(
            db,
            "login_failed",
            meta={
                "username": user.username,
                "user_id": user.id,
                "reason": "wrong_password",
            },
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="نام کاربری یا رمز عبور اشتباه است"
        )
    
    # Create access token
    access_token = create_access_token(subject=user.id)
    expires_in = settings.access_token_expire_minutes * 60
    
    # Log successful login
    audit(
        db,
        "login_success",
        actor_user_id=user.id,
        meta={"username": user.username},
    )
    
    return LoginResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=UserResponse.model_validate(user)
    )


@router.get("/me", response_model=UserResponse)
async def get_current_user_profile(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """Get current user profile."""
    from app.api.deps import get_current_user
    current_user = get_current_user(credentials, db)
    return UserResponse.model_validate(current_user)
