from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from fastapi.responses import JSONResponse
from db.schemas import TransactionCreate, TransactionDecision, TransactionFilters
from services.transactions import process_transaction
from db.database import Database, db
from services.auth import auth_client
from typing import Optional
from datetime import datetime

router = APIRouter(prefix="/transactions", tags=["Transactions"])


@router.post("", response_model=TransactionDecision, status_code=201)
async def create_transaction(
    transaction: TransactionCreate,
    current_user=Depends(auth_client.get_current_user),
):
    # Получаем профиль пользователя для контекста DSL
    user_profile = await db.get_user_profile_for_dsl(current_user.id)

    result = await process_transaction(
        transaction_data=transaction,
        current_user_id=current_user.id,
        current_user_role=current_user.role,
        user_profile=user_profile,
    )
    return result


@router.get("/{transaction_id}", response_model=TransactionDecision)
async def get_transaction(
    request: Request,
    transaction_id: str,
    current_user=Depends(auth_client.get_current_user),
):
    transaction = await db.get_transaction_with_rules(transaction_id)
    if not transaction:
        return JSONResponse(
            status_code=404,
            content={
                "code": "NOT_FOUND",
                "path": request.url.path,
                "details": {"transactionId": transaction_id},
            },
        )

    # Проверка прав доступа
    if (
        current_user.role != "ADMIN"
        and transaction.transaction.userId != current_user.id
    ):
        raise HTTPException(
            status_code=403, detail="Cannot access other user's transactions"
        )

    return transaction


@router.get("", response_model=list)
async def get_transactions_list(
    userId: Optional[str] = None,
    status: Optional[str] = None,
    isFraud: Optional[bool] = None,
    from_: Optional[datetime] = Query(None, alias="from"),
    to: Optional[datetime] = None,
    page: int = Query(0, ge=0),
    size: int = Query(20, ge=1, le=100),
    current_user=Depends(auth_client.get_current_user),
):
    # Для USER фильтр по userId игнорируется, только свои транзакции
    effective_user_id = userId if current_user.role == "ADMIN" else current_user.id

    transactions = await db.get_transactions_filtered(
        user_id=effective_user_id,
        status=status,
        is_fraud=isFraud,
        from_time=from_,
        to_time=to,
        page=page,
        size=size,
    )
    return transactions
