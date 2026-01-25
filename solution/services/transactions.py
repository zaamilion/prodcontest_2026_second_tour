from services.dsl import DslService
from fastapi.responses import JSONResponse
from db.database import Database
from db.schemas import TransactionCreate, TransactionDecision, RuleResult
from typing import Dict, Any, List
from datetime import datetime
from db.database import db
from fastapi import HTTPException


async def process_transaction(
    transaction_data: TransactionCreate,
    current_user_id: str,
    current_user_role: str,
    user_profile: Dict[str, Any],
) -> TransactionDecision:
    if current_user_role == "ADMIN":
        if not transaction_data.userId:
            raise HTTPException(422, detail="VALIDATION_FAILED")
        target_user_id = transaction_data.userId
    if current_user_role == "USER":
        if transaction_data.userId and transaction_data.userId != current_user_id:
            raise HTTPException(403, detail="FORBIDDEN")
        target_user_id = current_user_id
    if (
        transaction_data.location
        and (
            int(transaction_data.location.longitude is None)
            + int(transaction_data.location.longitude is None)
        )
        == 1
    ):
        raise HTTPException(403, detail="FORBIDDEN")
    user = await db.get_user_by_id(target_user_id)

    if not user:
        return JSONResponse(
            status_code=404,
            content={
                "code": "NOT_FOUND",
                "path": "/api/v1/transactions",
                "details": {"userId": target_user_id},
            },
        )
    if not user.isActive:
        raise HTTPException(403, detail="FORBIDDEN")

    # Загружаем активные правила
    rules = await db.get_active_anti_fraud_rules()

    rules.sort(key=lambda r: (r.priority, r.id))

    rule_results = []
    is_fraud = False

    # Применяем все правила
    context = {
        "transaction": {
            "amount": transaction_data.amount,
            "currency": transaction_data.currency,
            "merchantId": transaction_data.merchantId,
            "ipAddress": transaction_data.ipAddress,
            "deviceId": transaction_data.deviceId,
        },
        "user": {"age": user.age, "region": user.region},
    }
    is_fraud = False  # инициализация

    for rule in rules:
        try:
            matched = DslService.evaluate(rule.dslExpression, context)

            if matched:
                is_fraud = True
                description = f"Правило сработало: {rule.dslExpression} |  {context}"
            else:
                description = f"Правило не сработало: {rule.dslExpression} | {context}"

        except Exception as e:
            matched = False
            description = f"Ошибка выполнения правила: {str(e)} | {context}"

        rule_results.append(
            RuleResult(
                ruleId=str(rule.id),
                ruleName=rule.name,
                priority=rule.priority,
                enabled=rule.enabled,
                matched=matched,
                description=description,
            )
        )

    status = "DECLINED" if is_fraud else "APPROVED"

    transaction = await db.create_transaction(
        user_id=target_user_id,
        amount=transaction_data.amount,
        currency=transaction_data.currency,
        status=status,
        merchant_id=transaction_data.merchantId,
        merchant_category_code=transaction_data.merchantCategoryCode,
        timestamp=transaction_data.timestamp,
        ip_address=transaction_data.ipAddress,
        device_id=transaction_data.deviceId,
        channel=transaction_data.channel,
        location=transaction_data.location,
        is_fraud=is_fraud,
        metadata=transaction_data.metadata,
    )

    await db.save_rule_results(transaction.id, rule_results)

    return TransactionDecision(transaction=transaction, ruleResults=rule_results)
