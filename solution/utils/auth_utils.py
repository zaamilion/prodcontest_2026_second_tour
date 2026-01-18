from fastapi import HTTPException, status
from db.database import db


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
