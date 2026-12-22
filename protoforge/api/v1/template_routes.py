"""Protocol template management API routes (CRUD, import, search)."""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from protoforge.api.v1._helpers import (
    _get_database,
    _get_template_manager,
    ensure_no_point_overlap,
)
from protoforge.api.v1.auth import require_operator, require_viewer
from protoforge.models.template import TemplateDetail

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/templates")
async def list_templates(protocol: str | None = None, _user: dict[str, Any] = Depends(require_viewer)):
    tm = _get_template_manager()
    return {"templates": tm.list_templates(protocol=protocol)}


@router.get("/templates/search")
async def search_templates(q: str = "", protocol: str | None = None, tag: str | None = None,
                           limit: int | None = None, _user: dict[str, Any] = Depends(require_viewer)):
    tm = _get_template_manager()
    templates = tm.list_templates(protocol=protocol)

    if q:
        q_lower = q.lower()
        templates = [t for t in templates if
                     q_lower in t.name.lower() or
                     q_lower in (t.description or "").lower() or
                     any(q_lower in tag_item.lower() for tag_item in (t.tags or []))]

    if tag:
        templates = [t for t in templates if tag in (t.tags or [])]
    # FIXED(v1.13.4): 补 limit 参数——SDK/文档此前声明支持但服务端未实现（issue 自查）
    if limit is not None and limit > 0:
        templates = templates[:limit]
    return {"templates": templates}


@router.get("/templates/tags")
async def list_template_tags(_user: dict[str, Any] = Depends(require_viewer)):
    tm = _get_template_manager()
    templates = tm.list_templates()
    tags = set()

    for t in templates:
        for tag in (t.tags or []):
            tags.add(tag)
    return {"tags": sorted(tags)}


@router.get("/templates/{template_id}")
async def get_template(template_id: str, _user: dict[str, Any] = Depends(require_viewer)):
    tm = _get_template_manager()

    try:
        return tm.get_template(template_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post("/templates")
async def create_template(template: TemplateDetail, _user: dict[str, Any] = Depends(require_operator)):
    tm = _get_template_manager()
    db = _get_database()
    # FIXED: 模板点位地址重叠检测（含重叠配置的模板实例化后固定值失效/乱值）
    try:
        ensure_no_point_overlap(template.protocol, template.points)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    try:
        tm.add_template(template)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    db_ok = True
    db_err_msg = ""
    if db:
        try:
            await db.save_template(template)
        except Exception as db_err:
            db_ok = False
            db_err_msg = str(db_err)
            logger.exception("Failed to persist template %s: %s", template.id, db_err)
    resp = template.model_dump() if hasattr(template, 'model_dump') and callable(template.model_dump) else template
    if not db_ok:
        resp["_persistence_warning"] = f"Template created, but persistence failed: {db_err_msg}. Data will be lost after restart."
    return resp


@router.delete("/templates/{template_id}")
async def delete_template(template_id: str, _user: dict[str, Any] = Depends(require_operator)):
    tm = _get_template_manager()
    db = _get_database()
    try:
        tm.get_template(template_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    try:
        tm.remove_template(template_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    db_ok = True
    db_err_msg = ""
    if db:
        try:
            await db.delete_template(template_id)
        except Exception as db_err:
            db_ok = False
            db_err_msg = str(db_err)
            logger.exception("Failed to delete template %s from DB: %s", template_id, db_err)
    resp = {"status": "ok"}
    if not db_ok:
        resp["_persistence_warning"] = f"Template deleted from memory, but DB deletion failed: {db_err_msg}. Template may reappear after restart."
    return resp


@router.put("/templates/{template_id}")
async def update_template(template_id: str, data: dict[str, Any], _user: dict[str, Any] = Depends(require_operator)):
    if not isinstance(data, dict) or not data:
        raise HTTPException(status_code=400, detail="Request body must be a non-empty object")
    tm = _get_template_manager()
    db = _get_database()
    try:
        tm.get_template(template_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    data["id"] = template_id
    # FIXED: 模板点位地址重叠检测（dict 形式，ensure 内部兼容转换）
    try:
        ensure_no_point_overlap(data.get("protocol", ""), data.get("points") or [])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    updated = tm.update_template(template_id, data)
    db_ok = True
    db_err_msg = ""
    if db:
        try:
            await db.save_template(updated)
        except Exception as db_err:
            db_ok = False
            db_err_msg = str(db_err)
            logger.exception("Failed to update template %s in DB: %s", template_id, db_err)
    resp = updated.model_dump() if hasattr(updated, 'model_dump') and callable(updated.model_dump) else updated
    if not db_ok:
        resp["_persistence_warning"] = f"Template updated in memory, but persistence failed: {db_err_msg}. Changes will be lost after restart."
    return resp


@router.post("/templates/{template_id}/instantiate")
async def instantiate_template(
    template_id: str,
    device_id: str = Query(...),
    device_name: str = Query(...),
    body: dict[str, Any] | None = None,
    _user: dict[str, Any] = Depends(require_operator),
):
    protocol_config = None
    if body:
        protocol_config = body.get("protocol_config")
    tm = _get_template_manager()

    # FIXED: 模板实例化前做点位地址重叠检测（与 quick-create 等入口一致）
    try:
        template = tm.get_template(template_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    try:
        ensure_no_point_overlap(template.protocol, template.points)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    try:
        return tm.create_device_from_template(template_id, device_id, device_name, protocol_config)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/templates/{template_id}/export")  # FIXED-P1: 独立模板导出端点
async def export_template(template_id: str, _user: dict[str, Any] = Depends(require_viewer)):
    tm = _get_template_manager()
    try:
        template = tm.get_template(template_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    data = template.model_dump() if hasattr(template, 'model_dump') else template.dict() if hasattr(template, 'dict') else dict(template)
    data["schema_version"] = "1.0"
    return JSONResponse(content=data, headers={"Content-Disposition": f'attachment; filename="template_{template_id}.json"'})


class SCLImportRequest(BaseModel):
    scl: str
    ied: str = ""
    filename: str = ""


class SCLInspectRequest(BaseModel):
    scl: str
    filename: str = ""


@router.post("/templates/inspect-scl")
async def inspect_scl_template(
    req: SCLInspectRequest,
    _user: dict[str, Any] = Depends(require_viewer),
):
    """解析 SCL 并返回 IED 概况/点表摘要（不落库，供导入向导预览）。"""
    from protoforge.iec61850_scl import SCLParseError, parse_scl, scl_inspection

    try:
        doc = parse_scl(req.scl, source_name=req.filename or "<api>")
    except SCLParseError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if not doc.ieds:
        raise HTTPException(status_code=400, detail="SCL document contains no <IED>")
    return scl_inspection(doc)


@router.post("/templates/import-scl")
async def import_scl_template(
    req: SCLImportRequest,
    _user: dict[str, Any] = Depends(require_operator),
):
    """IEC 61850 SCL/ICD/CID/SCD → 设备模板（注册到 TemplateManager 并持久化）。"""
    from protoforge.iec61850_scl import (
        SCLParseError,
        build_report,
        ied_to_template,
        parse_scl,
    )

    try:
        doc = parse_scl(req.scl, source_name=req.filename or "<api>")
    except SCLParseError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if not doc.ieds:
        raise HTTPException(status_code=400, detail="SCL document contains no <IED>")

    if req.ied:
        ied = doc.get_ied(req.ied)
        if ied is None:
            raise HTTPException(
                status_code=400,
                detail=f"IED '{req.ied}' not found (available: {', '.join(doc.ied_names)})",
            )
    elif len(doc.ieds) == 1:
        ied = doc.ieds[0]
    else:
        raise HTTPException(
            status_code=400,
            detail=f"multiple IEDs found ({', '.join(doc.ied_names)}); specify 'ied'",
        )

    try:
        template = TemplateDetail(**ied_to_template(ied, doc))
        tm = _get_template_manager()
        tm.add_template(template)
    except (ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    db = _get_database()
    if db:
        try:
            await db.save_template(template)
        except Exception as db_err:
            logger.exception("Failed to persist SCL-imported template %s: %s",
                             template.id, db_err)

    return {
        "template": template.model_dump(),
        "report": build_report(doc, ied),
    }


@router.post("/templates/import")  # FIXED-P1: 独立模板导入端点
async def import_template(data: dict[str, Any], _user: dict[str, Any] = Depends(require_operator)):
    if not isinstance(data, dict) or not data.get("id") or not data.get("name"):
        raise HTTPException(status_code=400, detail="Template must have 'id' and 'name' fields")
    data.pop("schema_version", None)
    tm = _get_template_manager()
    db = _get_database()
    try:
        template = TemplateDetail(**data)
        # FIXED: 模板点位地址重叠检测
        ensure_no_point_overlap(template.protocol, template.points)
        tm.add_template(template)
    except (ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if db:
        try:
            await db.save_template(template)
        except Exception as db_err:
            logger.exception("Failed to persist imported template %s: %s", template.id, db_err)
    resp = template.model_dump() if hasattr(template, 'model_dump') else template.dict() if hasattr(template, 'dict') else dict(template)
    return resp
