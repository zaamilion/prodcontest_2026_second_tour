from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from db.schemas import (
    TransactionCreate,
    TransactionDecision,
    TransactionFilters,
    PaginatedResponse,
    BatchError,
    BatchResponse,
    BatchErrorItem,
    BatchDecisionItem,
    BatchTransactionRequest,
)
from services.transactions import process_transaction
from db.database import Database, db
from services.auth import auth_client
from typing import Optional
from datetime import datetime
from pydantic import ValidationError

router = APIRouter(prefix="/transactions", tags=["Transactions"])


@router.post("", response_model=TransactionDecision, status_code=201)
async def create_transaction(
    transaction: TransactionCreate,
    current_user=Depends(auth_client.get_current_user),
):
    user_profile = await db.get_user_profile_for_dsl(current_user.id)
    await db.update_user_last_seen(current_user.id, transaction.timestamp)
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

    if (
        current_user.role != "ADMIN"
        and transaction.transaction.userId != current_user.id
    ):
        raise HTTPException(
            status_code=403, detail="Cannot access other user's transactions"
        )
    await db.update_user_last_seen(current_user.id)
    return transaction


@router.get("", response_model=PaginatedResponse)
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
    if current_user.role == "ADMIN":
        filter_user_id = userId
    else:
        filter_user_id = current_user.id

    transactions, total = await db.get_transactions_with_count(
        user_id=filter_user_id,
        status=status,
        is_fraud=isFraud,
        from_time=from_,
        to_time=to,
        page=page,
        size=size,
    )
    await db.update_user_last_seen(current_user.id)
    return PaginatedResponse(items=transactions, page=page, size=size, total=total)


@router.post("/batch", response_model=BatchResponse)
async def create_batch_transactions(
    request: Request,
    current_user=Depends(auth_client.get_current_user),
):
    try:
        raw_data = await request.json()

        if not isinstance(raw_data, dict) or "items" not in raw_data:
            raise HTTPException(422, "Missing 'items' field")

        items = raw_data["items"]
        if not isinstance(items, list):
            raise HTTPException(422, "'items' must be an array")

        if len(items) == 0:
            raise HTTPException(422, "Array 'items' cannot be empty")
        if len(items) > 500:
            raise HTTPException(422, "Array 'items' cannot exceed 500 elements")

    except Exception as e:
        raise HTTPException(422, f"Invalid JSON: {str(e)}")
    results = []
    has_errors = False

    for index, transaction_item in enumerate(items):
        try:
            transaction_data = TransactionCreate(**transaction_item)

            user_profile = await db.get_user_profile_for_dsl(current_user.id)

            decision = await process_transaction(
                transaction_data=transaction_data,
                current_user_id=current_user.id,
                current_user_role=current_user.role,
                user_profile=user_profile,
            )

            results.append(BatchDecisionItem(index=index, decision=decision))
        except ValidationError as e:
            has_errors = True
            error_code = "VALIDATION_FAILED"
            message = "Validation or processing error"

            results.append(
                BatchErrorItem(
                    index=index, error=BatchError(code=error_code, message=message)
                )
            )

        except HTTPException as e:
            has_errors = True

            if e.status_code == 422:
                error_code = "VALIDATION_FAILED"
            elif e.status_code == 403:
                error_code = "FORBIDDEN"
            elif e.status_code == 404:
                error_code = "NOT_FOUND"
            else:
                error_code = "PROCESSING_ERROR"
            if isinstance(e.detail, str):
                message = e.detail
            elif isinstance(e.detail, dict) and "detail" in e.detail:
                message = e.detail["detail"]
            else:
                message = "Validation or processing error"

            results.append(
                BatchErrorItem(
                    index=index, error=BatchError(code=error_code, message=message)
                )
            )

        except Exception as e:
            has_errors = True
            results.append(
                BatchErrorItem(
                    index=index,
                    error=BatchError(code="PROCESSING_ERROR", message=str(e)),
                )
            )
    await db.update_user_last_seen(current_user.id)
    status_code = (
        status.HTTP_207_MULTI_STATUS if has_errors else status.HTTP_201_CREATED
    )
    return JSONResponse(
        status_code=status_code,
        content=jsonable_encoder({"items": [r.dict() for r in results]}),
    )
