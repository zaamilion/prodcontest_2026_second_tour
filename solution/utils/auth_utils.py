from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPAuthorizationCredentials
from db.database import db
from services.auth import auth_client, security


def get_token_from_header(header):
    if header.startswith("Bearer "):
        token = header.split(" ")[1]
        return token
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY)


async def get_current_user(data):
    user_id = data["user_id"]
    user = await db.get_user_by_id(user_id)
    if user.isActive == False:
        return
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return user


async def require_admin(role):
    if role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="ADMIN access required"
        )
    return True


async def get_current_user_if_admin(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    current_user = await auth_client.get_current_user(credentials)
    if current_user.role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="ADMIN access required"
        )
    return current_user
