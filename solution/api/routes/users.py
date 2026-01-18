from typing import Annotated, Union
from pydantic import Field
from fastapi import APIRouter, Header, HTTPException, status, Depends, Request, Query
from uuid import UUID
from services.auth import auth_client
from utils import auth_utils
from db import schemas
from db.database import db

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("")
async def get_users_list(
    page: int = Query(0, ge=0),
    size: int = Query(20, ge=1, le=100),
    current_user=Depends(auth_client.get_current_user),
):
    if current_user.role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only ADMIN can list users"
        )

    return await db.get_users_paginated(page=page, size=size)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user_by_admin(
    user_data: schemas.UserCreateByAdmin,
    current_user=Depends(auth_client.get_current_user),
):
    if current_user.role == "USER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="USER cannot create other users",
        )
    print(user_data)
    user = await auth_client.create_user(user_data, user_data.role)
    return user


@router.get("/me")
async def get_me(current_user=Depends(auth_client.get_current_user)):
    return current_user


@router.put("/me")
async def update_me(
    request: Request,
    update_data: schemas.UserUpdate,
    current_user=Depends(auth_client.get_current_user),
):
    raw_body = await request.json()
    if current_user.role == "USER":
        if "role" in raw_body or "isActive" in raw_body:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="USER cannot modify 'role' or 'isActive'",
            )
    updated_user = await db.update_user_full(
        current_user.id, update_data, current_user.role
    )
    return updated_user


@router.get("/{user_id}")
async def get_user_by_id(
    user_id: UUID, current_user=Depends(auth_client.get_current_user)
):
    if current_user.role != "ADMIN" and str(current_user.id) != str(user_id):
        raise HTTPException(status_code=403, detail="Access denied")
    target_user = await db.get_user_by_id(str(user_id))
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")

    return target_user


@router.put("/{user_id}")
async def update_user_by_id(
    user_id: UUID,
    request: Request,
    update_data: schemas.UserUpdate,
    current_user=Depends(auth_client.get_current_user),
):

    raw_body = await request.json()
    if current_user.role == "USER":
        if str(user_id) != current_user.id:
            raise HTTPException(status_code=403, detail="Access denied")
        if "role" in raw_body or "isActive" in raw_body:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="USER cannot modify 'role' or 'isActive'",
            )
    target_user = await db.get_user_by_id(str(user_id))
    updated_user = await db.update_user_full(
        target_user.id, update_data, current_user.role
    )
    return updated_user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: UUID, current_user=Depends(auth_client.get_current_user)
):
    print(current_user.dict())
    if current_user.role == "USER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="USER cannot delete other users",
        )
    deactivated_user = await db.deactivate_user(user_id)
    if deactivated_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User doesn't exists"
        )
    return None  # 204
