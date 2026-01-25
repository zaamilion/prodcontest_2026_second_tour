from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.responses import JSONResponse
from services.dsl import DslService
from db.schemas import *
from utils.auth_utils import get_current_user_if_admin
from db.database import db
from utils import exceptions

router = APIRouter(prefix="/fraud-rules", tags=["Anti-Fraud Rules"])


@router.post("/validate", response_model=DslValidateResponse)
async def validate_dsl(
    request: DslValidateRequest, current_user=Depends(get_current_user_if_admin)
):
    await db.update_user_last_seen(current_user.id)
    return DslService.validate(request.dslExpression)


@router.post("", response_model=AntiFraudRuleResponse, status_code=201)
async def create_rule(
    request: Request,
    rule: AntiFraudRuleCreate,
    current_user=Depends(get_current_user_if_admin),
):
    validation = DslService.validate(rule.dslExpression)
    if not validation["isValid"]:
        return exceptions.DSL_VALIDATION_ERROR(request, validation["errors"])

    created = await db.create_anti_fraud_rule(rule)
    if not created:
        raise HTTPException(status_code=409, detail="RULE_NAME_ALREADY_EXISTS")
    await db.update_user_last_seen(current_user.id)
    return created


@router.get("", response_model=List[AntiFraudRuleResponse])
async def get_rules_list(current_user=Depends(get_current_user_if_admin)):
    await db.update_user_last_seen(current_user.id)
    return await db.get_all_anti_fraud_rules()


@router.get("/{rule_id}", response_model=AntiFraudRuleResponse)
async def get_rule(
    request: Request,
    rule_id: str,
    current_user=Depends(get_current_user_if_admin),
):
    rule = await db.get_anti_fraud_rule_by_id(rule_id)
    if not rule:
        return JSONResponse(
            status_code=404,
            content={
                "code": "NOT_FOUND",
                "path": request.url.path,
                "details": {"ruleId": rule_id},
            },
        )
    await db.update_user_last_seen(current_user.id)
    return rule


@router.put("/{rule_id}", response_model=AntiFraudRuleResponse)
async def update_rule(
    request: Request,
    rule_id: str,
    update: AntiFraudRuleUpdate,
    current_user=Depends(get_current_user_if_admin),
):
    validation = DslService.validate(update.dslExpression)
    if not validation["isValid"]:
        return exceptions.DSL_VALIDATION_ERROR(request, validation["errors"])

    updated = await db.update_anti_fraud_rule(rule_id, update)
    if not updated:
        return JSONResponse(
            status_code=404,
            content={
                "code": "NOT_FOUND",
                "path": request.url.path,
                "details": {"ruleId": rule_id},
            },
        )
    await db.update_user_last_seen(current_user.id)
    return updated


@router.delete("/{rule_id}", status_code=204)
async def delete_rule(
    request: Request,
    rule_id: str,
    current_user=Depends(get_current_user_if_admin),
):
    success = await db.delete_anti_fraud_rule(rule_id)
    if not success:
        return JSONResponse(
            status_code=404,
            content={
                "code": "NOT_FOUND",
                "path": request.url.path,
                "details": {"ruleId": rule_id},
            },
        )
    await db.update_user_last_seen(current_user.id)
