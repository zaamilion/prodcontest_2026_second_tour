# routes/anti_fraud.py
from fastapi import APIRouter, Depends, HTTPException, status
from db.schemas import AntiFraudRuleCreate, AntiFraudRuleUpdate, AntiFraudRuleResponse
from db.database import db
from services.auth import auth_client
from utils.auth_utils import get_current_user_if_admin

router = APIRouter(prefix="/fraud-rules", tags=["Anti-Fraud Rules"])


@router.post(
    "",
    response_model=AntiFraudRuleResponse,
    status_code=201,
)
async def create_rule(
    rule: AntiFraudRuleCreate,
    current_user=Depends(get_current_user_if_admin),
):
    created = await db.create_anti_fraud_rule(rule)
    if not created:
        raise HTTPException(status_code=409, detail="Rule creation failed")
    return created


@router.get("")
async def get_rules_list(current_user=Depends(get_current_user_if_admin)):
    response = await db.get_all_anti_fraud_rules()
    return response


@router.get(
    "/{rule_id}",
    response_model=AntiFraudRuleResponse,
)
async def get_rule(
    rule_id: str,
    current_user=Depends(get_current_user_if_admin),
):
    rule = await db.get_anti_fraud_rule_by_id(rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    return rule


@router.put(
    "/{rule_id}",
    response_model=AntiFraudRuleResponse,
)
async def update_rule(
    rule_id: str,
    update: AntiFraudRuleUpdate,
    current_user=Depends(get_current_user_if_admin),
):
    updated = await db.update_anti_fraud_rule(rule_id, update)
    if not updated:
        raise HTTPException(status_code=404, detail="Rule not found")
    return updated


@router.delete("/{rule_id}", status_code=204)
async def delete_rule(
    rule_id: str,
    current_user=Depends(get_current_user_if_admin),
):
    success = await db.delete_anti_fraud_rule(rule_id)
    if not success:
        raise HTTPException(status_code=404, detail="Rule not found")
