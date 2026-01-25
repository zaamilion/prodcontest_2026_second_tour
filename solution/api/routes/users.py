from typing import Annotated, Union

from pydantic import Field
from fastapi import APIRouter, Header, HTTPException, status, Depends, Request, Query
from fastapi.responses import JSONResponse
from uuid import UUID
from services.auth import auth_client
from utils.auth_utils import require_admin, get_current_user_if_admin
from db import schemas
from db.database import db

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("")
async def get_users_list(
    page: int = Query(0, ge=0),
    size: int = Query(20, ge=1, le=100),
    current_user=Depends(auth_client.get_current_user),
):
    await require_admin(current_user.role)
    await db.update_user_last_seen(current_user.id)
    return await db.get_users_paginated(page=page, size=size)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user_by_admin(
    user_data: schemas.UserCreateByAdmin,
    current_user=Depends(get_current_user_if_admin),
):

    user = await auth_client.create_user(user_data, user_data.role)
    await db.update_user_last_seen(current_user.id)
    return user


@router.get("/me")
async def get_me(current_user=Depends(auth_client.get_current_user)):
    await db.update_user_last_seen(current_user.id)
    return current_user


@router.put("/me")
async def update_me(
    request: Request,
    update_data: schemas.UserUpdate,
    current_user=Depends(auth_client.get_current_user),
):
    raw_body = await request.json()
    if "role" in raw_body or "isActive" in raw_body:
        await require_admin(current_user.role)
    updated_user = await db.update_user_full(
        current_user.id, update_data, current_user.role
    )
    await db.update_user_last_seen(current_user.id)
    return updated_user


@router.get("/{user_id}")
async def get_user_by_id(
    request: Request, user_id: UUID, current_user=Depends(auth_client.get_current_user)
):
    if str(current_user.id) != str(user_id):
        await require_admin(current_user.role)
    target_user = await db.get_user_by_id(str(user_id))
    if not target_user:
        return JSONResponse(
            status_code=404,
            content={
                "code": "NOT_FOUND",
                "path": request.url.path,
                "details": {"userId": str(user_id)},
            },
        )
    await db.update_user_last_seen(current_user.id)
    return target_user


@router.put("/{user_id}")
async def update_user_by_id(
    user_id: UUID,
    request: Request,
    update_data: schemas.UserUpdate,
    current_user=Depends(auth_client.get_current_user),
):

    raw_body = await request.json()

    if (
        (str(user_id) != current_user.id)
        or "role" in raw_body
        or "isActive" in raw_body
    ):
        await require_admin(current_user.role)
    target_user = await db.get_user_by_id(str(user_id))
    updated_user = await db.update_user_full(
        target_user.id, update_data, current_user.role
    )
    await db.update_user_last_seen(current_user.id)
    return updated_user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    request: Request, user_id: UUID, current_user=Depends(auth_client.get_current_user)
):
    await require_admin(current_user.role)
    deactivated_user = await db.deactivate_user(user_id)
    if deactivated_user is None:
        return JSONResponse(
            status_code=404,
            content={
                "code": "NOT_FOUND",
                "path": request.url.path,
                "details": {"userId": user_id},
            },
        )
    await db.update_user_last_seen(current_user.id)
    return None
