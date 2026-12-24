"""联动模板 API —— 列出 / 套用 / 自定义模板管理（v1.23.0 联动模板库）."""

import logging
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException

from protoforge.api.v1.auth import require_operator, require_viewer
from protoforge.engine.rule_templates import (
    apply_template,
    delete_custom_template,
    extract_template_from_rule,
    list_templates,
    save_custom_template,
)

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/rule-templates")
async def list_rule_templates(_user: dict[str, Any] = Depends(require_viewer)):
    """列出全部联动模板（内置 + 自定义），含参数表单定义。"""
    return {"templates": list_templates()}


@router.post("/rule-templates/apply")
async def apply_rule_template(body: dict[str, Any] = Body(...),
                              _user: dict[str, Any] = Depends(require_operator)):
    """套用模板生成规则（可直接存入 scenario.rules / 画布连线）。

    body: {template_id, params?, source_device_id, target_device_id?, source_device_name?, target_device_name?}
    """
    template_id = str(body.get("template_id") or "")
    if not template_id:
        raise HTTPException(status_code=400, detail="template_id is required")
    if not body.get("source_device_id"):
        raise HTTPException(status_code=400, detail="source_device_id is required")
    try:
        rules = apply_template(
            template_id,
            body.get("params") or {},
            str(body.get("source_device_id")),
            str(body.get("target_device_id") or body.get("source_device_id")),
            str(body.get("source_device_name") or ""),
            str(body.get("target_device_name") or ""),
        )
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"rules": rules, "count": len(rules)}


@router.post("/rule-templates")
async def create_rule_template(body: dict[str, Any] = Body(...),
                               _user: dict[str, Any] = Depends(require_operator)):
    """保存自定义模板（P2「导出为模板」：规则 → 模板沉淀复用）。

    body: {rule: {...}, name?, description?} 或完整模板 dict（含 params/rule）。
    """
    rule = body.get("rule")
    if not isinstance(rule, dict):
        raise HTTPException(status_code=400, detail="rule (dict) is required")
    if not rule.get("source_point"):
        raise HTTPException(status_code=400, detail="rule.source_point is required")
    template = extract_template_from_rule(
        rule,
        name=str(body.get("name") or ""),
        description=str(body.get("description") or ""),
    )
    saved = save_custom_template(template)
    return {"template": saved}


@router.delete("/rule-templates/{template_id}")
async def remove_rule_template(template_id: str, _user: dict[str, Any] = Depends(require_operator)):
    """删除自定义模板（内置模板不可删）。"""
    if not delete_custom_template(template_id):
        raise HTTPException(status_code=404, detail=f"Custom template not found: {template_id}")
    return {"status": "ok"}
