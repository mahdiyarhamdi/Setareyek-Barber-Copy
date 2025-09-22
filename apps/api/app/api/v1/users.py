from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

from app.db.session import get_db
from app.api.deps import get_current_user, role_required
from app.db.models import User, RoleEnum
from app.core.security import get_password_hash
from app.core.audit import audit

router = APIRouter(prefix="/v1/users", tags=["users"])


class EmailUpdateRequest(BaseModel):
    email: str


class EmailUpdateResponse(BaseModel):
    message: str
    email: str


class UserCreateRequest(BaseModel):
    username: str
    password: str
    first_name: str
    last_name: str
    email: Optional[str] = None
    role: RoleEnum = RoleEnum.customer


class UserCreateResponse(BaseModel):
    id: int
    username: str
    first_name: str
    last_name: str
    email: Optional[str]
    role: RoleEnum
    is_active: bool
    
    class Config:
        from_attributes = True


class UserListResponse(BaseModel):
    id: int
    username: str
    first_name: str
    last_name: str
    email: Optional[str]
    role: RoleEnum
    is_active: bool
    created_at: str
    
    class Config:
        from_attributes = True


class UserListPaginatedResponse(BaseModel):
    users: List[UserListResponse]
    total: int
    page: int
    per_page: int
    total_pages: int


@router.get("", response_model=UserListPaginatedResponse)
async def get_users(
    page: int = 1,
    per_page: int = 25,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Get all users.
    Only accessible by admin users.
    """
    try:
        # Validate pagination parameters
        if page < 1:
            page = 1
        if per_page < 1 or per_page > 100:
            per_page = 25
        
        # Get total count
        total = db.query(User).count()
        
        # Calculate pagination
        offset = (page - 1) * per_page
        total_pages = (total + per_page - 1) // per_page
        
        # Get paginated users
        users = db.query(User).order_by(User.created_at.desc()).offset(offset).limit(per_page).all()
        
        users_response = []
        for user in users:
            user_dict = {
                'id': user.id,
                'username': user.username,
                'first_name': user.first_name,
                'last_name': user.last_name,
                'email': user.email,
                'role': user.role,
                'is_active': user.is_active,
                'created_at': user.created_at.isoformat()
            }
            users_response.append(UserListResponse(**user_dict))
        
        return UserListPaginatedResponse(
            users=users_response,
            total=total,
            page=page,
            per_page=per_page,
            total_pages=total_pages
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="خطا در واکشی لیست کاربران"
        )


@router.post("", response_model=UserCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    request: UserCreateRequest,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Create a new user.
    Only accessible by admin users.
    """
    try:
        # Check if username already exists
        existing_user = db.query(User).filter(User.username == request.username).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="این نام کاربری قبلاً استفاده شده است"
            )
        
        # Check if email already exists (if provided)
        if request.email:
            existing_email = db.query(User).filter(User.email == request.email).first()
            if existing_email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="این ایمیل قبلاً استفاده شده است"
                )
        
        # Create new user
        new_user = User(
            username=request.username,
            password_hash=get_password_hash(request.password),
            first_name=request.first_name,
            last_name=request.last_name,
            email=request.email,
            role=request.role,
            is_active=True
        )
        
        db.add(new_user)
        db.flush()  # Get the ID without committing
        
        # Audit log
        audit(
            db=db,
            action="create_user",
            actor_user_id=current_user.id,
            meta={
                "new_user_id": new_user.id,
                "username": request.username,
                "role": request.role.value
            }
        )
        
        db.commit()
        db.refresh(new_user)
        
        return UserCreateResponse.model_validate(new_user)
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="خطا در ایجاد کاربر"
        )


@router.put("/me/email", response_model=EmailUpdateResponse)
async def update_my_email(
    request: EmailUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update current user's email address.
    Available to all authenticated users.
    """
    try:
        # Check if email already exists for another user
        existing_user = db.query(User).filter(
            User.email == request.email,
            User.id != current_user.id
        ).first()
        
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="این ایمیل قبلاً توسط کاربر دیگری استفاده شده است"
            )
        
        # Store old email for audit
        old_email = current_user.email
        
        # Update user's email
        current_user.email = request.email
        
        # Audit log
        audit(
            db=db,
            action="update_email",
            actor_user_id=current_user.id,
            meta={
                "old_email": old_email,
                "new_email": request.email
            }
        )
        
        db.commit()
        db.refresh(current_user)
        
        return EmailUpdateResponse(
            message="ایمیل شما با موفقیت به‌روزرسانی شد",
            email=request.email
        )
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="خطا در به‌روزرسانی ایمیل"
        )


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Delete a user.
    Only accessible by admin users.
    """
    try:
        # Get the user to delete
        user_to_delete = db.query(User).filter(User.id == user_id).first()
        if not user_to_delete:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="کاربر یافت نشد"
            )
        
        # Prevent admin from deleting themselves
        if user_to_delete.id == current_user.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="شما نمی‌توانید خودتان را حذف کنید"
            )
        
        # Store user info for audit before deletion
        deleted_user_info = {
            "user_id": user_to_delete.id,
            "username": user_to_delete.username,
            "first_name": user_to_delete.first_name,
            "last_name": user_to_delete.last_name,
            "role": user_to_delete.role.value
        }
        
        # Delete the user
        db.delete(user_to_delete)
        
        # Audit log
        audit(
            db=db,
            action="delete_user",
            actor_user_id=current_user.id,
            meta=deleted_user_info
        )
        
        db.commit()
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="خطا در حذف کاربر"
        )


class UserUpdateRequest(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    username: Optional[str] = None
    email: Optional[str] = None
    role: Optional[RoleEnum] = None
    is_active: Optional[bool] = None


@router.put("/{user_id}", response_model=UserCreateResponse)
async def update_user(
    user_id: int,
    request: UserUpdateRequest,
    current_user: User = Depends(role_required([RoleEnum.admin])),
    db: Session = Depends(get_db)
):
    """
    Update a user.
    Only accessible by admin users.
    """
    try:
        # Get the user to update
        user_to_update = db.query(User).filter(User.id == user_id).first()
        if not user_to_update:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="کاربر یافت نشد"
            )
        
        # Check if username already exists (if being updated)
        if request.username and request.username != user_to_update.username:
            existing_user = db.query(User).filter(
                User.username == request.username,
                User.id != user_id
            ).first()
            if existing_user:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="این نام کاربری قبلاً استفاده شده است"
                )
        
        # Check if email already exists (if being updated)
        if request.email and request.email != user_to_update.email:
            existing_email = db.query(User).filter(
                User.email == request.email,
                User.id != user_id
            ).first()
            if existing_email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="این ایمیل قبلاً استفاده شده است"
                )
        
        # Store original values for audit
        original_data = {
            "first_name": user_to_update.first_name,
            "last_name": user_to_update.last_name,
            "username": user_to_update.username,
            "email": user_to_update.email,
            "role": user_to_update.role.value,
            "is_active": user_to_update.is_active
        }
        
        # Update only provided fields
        if request.first_name is not None:
            user_to_update.first_name = request.first_name
        if request.last_name is not None:
            user_to_update.last_name = request.last_name
        if request.username is not None:
            user_to_update.username = request.username
        if request.email is not None:
            user_to_update.email = request.email
        if request.role is not None:
            user_to_update.role = request.role
        if request.is_active is not None:
            user_to_update.is_active = request.is_active
        
        # Audit log
        changes = {}
        if request.first_name is not None and request.first_name != original_data["first_name"]:
            changes["first_name"] = {"from": original_data["first_name"], "to": request.first_name}
        if request.last_name is not None and request.last_name != original_data["last_name"]:
            changes["last_name"] = {"from": original_data["last_name"], "to": request.last_name}
        if request.username is not None and request.username != original_data["username"]:
            changes["username"] = {"from": original_data["username"], "to": request.username}
        if request.email is not None and request.email != original_data["email"]:
            changes["email"] = {"from": original_data["email"], "to": request.email}
        if request.role is not None and request.role.value != original_data["role"]:
            changes["role"] = {"from": original_data["role"], "to": request.role.value}
        if request.is_active is not None and request.is_active != original_data["is_active"]:
            changes["is_active"] = {"from": original_data["is_active"], "to": request.is_active}
        
        if changes:
            audit(
                db=db,
                action="update_user",
                actor_user_id=current_user.id,
                meta={
                    "user_id": user_id,
                    "username": user_to_update.username,
                    "changes": changes
                }
            )
        
        db.commit()
        db.refresh(user_to_update)
        
        return UserCreateResponse.model_validate(user_to_update)
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="خطا در به‌روزرسانی کاربر"
        )
