"""Device management API routes (CRUD, start/stop, config)."""

import contextlib
import json
import csv as _csv
import io as _io
import logging
import math
import os
import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from protoforge.api.v1._helpers import (
    _get_database,
    _get_engine,
    _get_log_bus,
    _trigger_webhook_safe,
    ensure_no_point_overlap,
)
from protoforge.api.v1.auth import require_operator, require_viewer
from protoforge.models.device import DeviceConfig, PointConfig, normalize_point_value

router = APIRouter()
logger = logging.getLogger(__name__)

# FIXED(security): 设备 ID 只允许 URL 安全字符（RFC3986 unreserved）。
# 含 '/'、'<'、'>' 等字符的 ID 在 Starlette 解码后无法匹配单段 path param，
# DELETE /devices/{device_id} 返回 405——设备变成 API/UI 都删不掉的僵尸设备
#（实测：'device<script>alert(1)</script>'）。入口校验堵新增，存量脏数据
# 用 DELETE /api/v1/devices?id=<raw>（query 参数不参与路由匹配）删除。
_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_\-\.~]+$")


def _validate_device_id(device_id: str) -> None:
    if not _DEVICE_ID_RE.match(device_id or ""):
        raise HTTPException(
            status_code=400,
            detail=(
                f"Device ID '{device_id}' contains characters not allowed. "
                "Use letters, digits, '_', '-', '.', '~' only."
            ),
        )


@router.get("/devices")
async def list_devices(protocol: str | None = None, _user: dict[str, Any] = Depends(require_viewer)):
    engine = _get_engine()
    return {"devices": engine.list_devices(protocol=protocol)}


@router.post("/devices")
async def create_device(config: DeviceConfig, _user: dict[str, Any] = Depends(require_operator)):
    if not config.name or not config.name.strip():
        raise HTTPException(status_code=400, detail="Device name is required")
    if not config.id or not config.id.strip():
        raise HTTPException(status_code=400, detail="Device ID is required")
    if len(config.id) > 64:
        raise HTTPException(status_code=400, detail="Device ID must not exceed 64 characters")
    if len(config.name) > 128:
        raise HTTPException(status_code=400, detail="Device name must not exceed 128 characters")
    config.name = config.name.strip()
    config.id = config.id.strip()
    _validate_device_id(config.id)
    # FIXED: 同设备点位地址重叠检测（多字节类型占多个寄存器，重叠互相覆盖数据）
    try:
        ensure_no_point_overlap(config.protocol, config.points)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    engine = _get_engine()
    db = _get_database()
    log_bus = _get_log_bus()

    try:
        result = await engine.create_device(config)
        db_ok = True
        db_err_msg = ""
        if db is not None:  # FIXED: 添加db空值检查，避免AttributeError
            try:
                await db.save_device(config)
            except Exception as db_err:
                db_ok = False
                db_err_msg = str(db_err)
                logger.exception("Failed to save device %s to DB: %s", config.id, db_err)
                try:  # FIXED-P1: 持久化失败时回滚内存中的设备创建
                    await engine.remove_device(config.id)
                except Exception as rollback_err:
                    logger.exception("Failed to rollback device %s after DB save failure: %s", config.id, rollback_err)
                raise HTTPException(status_code=500, detail=f"Device persistence failed: {db_err_msg}") from db_err
        try:
            await engine.start_device(config.id)
        except Exception as start_err:
            logger.warning("Device %s created but auto-start failed: %s", config.id, start_err)
        log_bus.emit(config.protocol, "system", config.id, "device_created", f"Device {config.name} created", {"device_id": config.id})
        resp = result.model_dump() if hasattr(result, 'model_dump') and callable(result.model_dump) else result
        if not db_ok:
            resp["_persistence_warning"] = f"Device created in memory, but persistence failed: {db_err_msg}. Data will be lost after restart."
        return resp

    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.exception("Failed to create device %s: %s", config.id, e)
        raise HTTPException(status_code=500, detail=f"Failed to create device: {e}") from e


@router.post("/devices/quick-create")
async def quick_create_device(params: dict[str, Any], _user: dict[str, Any] = Depends(require_operator)):
    template_id = params.get("template_id", "")
    device_name = params.get("name", "")
    if not isinstance(template_id, str) or not isinstance(device_name, str):
        raise HTTPException(status_code=400, detail="template_id and name must be strings")
    template_id = template_id.strip()
    device_name = device_name.strip()
    device_id = params.get("id") or device_name.lower().replace(" ", "-").replace("(", "").replace(")", "") or str(uuid.uuid4())[:8]
    if not isinstance(device_id, str):
        raise HTTPException(status_code=400, detail="id must be a string")
    device_id = re.sub(r'[^a-zA-Z0-9_\-]', '-', device_id).strip('-') or str(uuid.uuid4())[:8]
    protocol_config = params.get("protocol_config", {})
    if not isinstance(protocol_config, dict):
        raise HTTPException(status_code=400, detail="protocol_config must be an object")

    if not template_id or not template_id.strip():
        raise HTTPException(status_code=400, detail="template_id is required")
    if not device_name or not device_name.strip():
        raise HTTPException(status_code=400, detail="name is required")
    from protoforge.api.v1._helpers import _get_template_manager
    tm = _get_template_manager()
    template = tm.get_template(template_id)

    if not template:
        raise HTTPException(status_code=404, detail=f"Template not found: {template_id}")

    merged_config = {**(template.protocol_config or {}), **protocol_config}
    config = DeviceConfig(
        id=device_id, name=device_name,
        protocol=template.protocol, template_id=template_id,
        points=template.points or [], protocol_config=merged_config,
    )
    # FIXED: 同设备点位地址重叠检测（模板本身含重叠配置时在此拦截）
    try:
        ensure_no_point_overlap(config.protocol, config.points)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    engine = _get_engine()
    db = _get_database()
    log_bus = _get_log_bus()

    try:
        result = await engine.create_device(config)
        db_ok = True
        db_err_msg = ""
        if db is not None:  # FIXED: 添加db空值检查，避免AttributeError
            try:
                await db.save_device(config)
            except Exception as db_err:
                db_ok = False
                db_err_msg = str(db_err)
                logger.exception("Failed to save device %s to DB (quick-create): %s", config.id, db_err)
        try:
            await engine.start_device(device_id)
        except Exception as start_err:
            logger.warning("quick-create: device %s created but start failed: %s", device_id, start_err)
        log_bus.emit(config.protocol, "system", config.id, "device_created", f"Device {device_name} created via quick-create", {"device_id": config.id})

        resp = result.model_dump() if hasattr(result, 'model_dump') and callable(result.model_dump) else result
        if not db_ok:
            resp["_persistence_warning"] = f"Device created in memory, but persistence failed: {db_err_msg}. Data will be lost after restart."
        return resp
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.exception("Failed to quick-create device %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to quick-create device: {e}") from e


@router.post("/devices/batch")
async def batch_create_devices(
    configs: list[DeviceConfig],
    atomic: bool = False,
    _user: dict[str, Any] = Depends(require_operator),
):
    """批量创建设备

    Args:
        atomic: 如果为 True，则所有设备要么全部创建成功，要么全部回滚
    """
    if not configs:
        raise HTTPException(status_code=400, detail="configs must not be empty")

    engine = _get_engine()
    db = _get_database()
    results = []
    created_devices = []  # 跟踪已创建的设备，用于回滚

    try:
        for config in configs:
            try:
                # FIXED: 同设备点位地址重叠检测（含在 per-device try 内，失败记入 error 列表/原子回滚）
                ensure_no_point_overlap(config.protocol, config.points)
                info = await engine.create_device(config)
                created_devices.append(config.id)
                db_ok = True
                if db:
                    try:
                        await db.save_device(config)
                    except Exception as db_err:
                        db_ok = False
                        logger.exception("Failed to persist device %s: %s", config.id, db_err)
                try:
                    await engine.start_device(config.id)
                except Exception as start_err:
                    logger.warning("Device %s batch-created but auto-start failed: %s", config.id, start_err)
                item = info.model_dump() if hasattr(info, 'model_dump') and callable(info.model_dump) else {"id": config.id, "name": config.name, "protocol": config.protocol}
                if not db_ok:
                    item["_persistence_warning"] = "Persistence failed, data will be lost after restart"
                results.append(item)
            except Exception as e:
                logger.warning("Batch create device %s failed: [%s] %s", config.id, type(e).__name__, e)

                # FIXED: 原子模式下，失败时回滚已创建的设备
                if atomic and created_devices:
                    logger.info("Atomic batch failed, rolling back %d devices", len(created_devices))
                    for dev_id in reversed(created_devices):
                        try:
                            await engine.remove_device(dev_id)
                            if db:
                                try:
                                    await db.delete_device(dev_id)
                                except Exception as del_err:
                                    logger.debug("Failed to delete device %s from DB during rollback: %s", dev_id, del_err)
                            logger.info("Rolled back device: %s", dev_id)
                        except Exception as rollback_err:
                            logger.exception("Failed to rollback device %s: %s", dev_id, rollback_err)

                    return {
                        "status": "failed",
                        "reason": f"Device {config.id} creation failed: {str(e)}",
                        "rolled_back": len(created_devices),
                        "failed_at": config.id,
                        "error": str(e),
                    }

                results.append({"id": config.id, "error": str(e)})

        created_count = sum(1 for r in results if "error" not in r)
        return {"status": "ok", "created": created_count, "total": len(results), "devices": results}

    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except Exception as e:
        # 捕获意外错误，确保回滚
        if atomic and created_devices:
            logger.info("Atomic batch failed with unexpected error, rolling back %d devices", len(created_devices))
            for dev_id in reversed(created_devices):
                try:
                    await engine.remove_device(dev_id)
                    if db:
                        try:
                            await db.delete_device(dev_id)
                        except Exception as del_err:
                            logger.debug("Failed to delete device %s from DB during rollback: %s", dev_id, del_err)
                except Exception as rollback_err:
                    logger.exception("Failed to rollback device %s: %s", dev_id, rollback_err)

        logger.exception("Batch creation failed unexpectedly")
        raise HTTPException(status_code=500, detail=f"Batch creation failed: {str(e)}") from e


@router.post("/devices/batch/delete")
async def batch_delete_devices(device_ids: list[str] = Body(..., embed=True), _user: dict[str, Any] = Depends(require_operator)):
    engine = _get_engine()
    db = _get_database()
    deleted = 0
    errors = []

    for device_id in device_ids:
        try:
            await engine.remove_device(device_id)
            if db:
                try:
                    await db.delete_device(device_id)
                except Exception as db_err:
                    logger.exception("Failed to delete device %s from DB: %s", device_id, db_err)
                    errors.append({"id": device_id, "error": f"Deleted from memory but DB deletion failed: {db_err}"})
                    deleted += 1
                    continue
            deleted += 1
        except ValueError as e:
            errors.append({"id": device_id, "error": str(e)})
    return {"status": "ok", "deleted": deleted, "errors": errors}


@router.post("/devices/batch/start")
async def batch_start_devices(device_ids: list[str] = Body(..., embed=True), _user: dict[str, Any] = Depends(require_operator)):
    engine = _get_engine()
    started = 0
    errors = []

    for device_id in device_ids:
        try:
            await engine.start_device(device_id)
            started += 1
        except Exception as e:
            logger.debug("batch_start_devices: ignored exception: %s", e)
            errors.append({"id": device_id, "error": str(e)})

    return {"status": "ok", "started": started, "errors": errors}


@router.post("/devices/batch/stop")
async def batch_stop_devices(device_ids: list[str] = Body(..., embed=True), _user: dict[str, Any] = Depends(require_operator)):
    engine = _get_engine()
    stopped = 0
    errors = []
    for device_id in device_ids:
        try:
            await engine.stop_device(device_id)
            stopped += 1
        except Exception as e:
            logger.debug("batch_stop_devices: ignored exception: %s", e)
            errors.append({"id": device_id, "error": str(e)})

    return {"status": "ok", "stopped": stopped, "errors": errors}


# ---------------------------------------------------------------------------
# Device clone (must be before /devices/{device_id} route)
# ---------------------------------------------------------------------------


@router.post("/devices/{device_id}/clone")
async def clone_device(device_id: str, params: dict[str, Any] = Body(default={}),
                       _user: dict[str, Any] = Depends(require_operator)):
    """Clone an existing device with a new ID and name.

    Body params (all optional):
      - new_id: new device ID (auto-generated if not provided)
      - new_name: new device name (defaults to "{original} Copy")
      - auto_start: whether to auto-start the cloned device (default True)
    """
    engine = _get_engine()
    db = _get_database()
    log_bus = _get_log_bus()

    # Get the original device config from engine instance directly
    instance = engine._devices.get(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")

    original_config = instance.config

    new_id = params.get("new_id") or f"{device_id}-copy-{uuid.uuid4().hex[:6]}"
    _validate_device_id(new_id)
    new_name = params.get("new_name") or f"{original_config.name} Copy"
    auto_start = params.get("auto_start", True)

    # Validate new ID
    new_id = re.sub(r'[^a-zA-Z0-9_\-]', '-', new_id).strip('-')
    if not new_id:
        new_id = f"dev-copy-{uuid.uuid4().hex[:6]}"

    # Check if new ID already exists
    if new_id in engine._devices:
        raise HTTPException(status_code=409, detail=f"Device ID already exists: {new_id}")

    # Create cloned config
    cloned_config = DeviceConfig(
        id=new_id,
        name=new_name,
        protocol=original_config.protocol,
        template_id=original_config.template_id,
        points=[p.model_copy() for p in original_config.points],
        protocol_config=dict(original_config.protocol_config) if original_config.protocol_config else {},
    )

    try:
        # FIXED: 同设备点位地址重叠检测（克隆设备与原设备同点位，原配置重叠时拦截）
        ensure_no_point_overlap(cloned_config.protocol, cloned_config.points)
        result = await engine.create_device(cloned_config)
        if db:
            try:
                await db.save_device(cloned_config)
            except Exception as db_err:
                logger.exception("Failed to persist cloned device %s: %s", new_id, db_err)
        if auto_start:
            try:
                await engine.start_device(new_id)
            except Exception as start_err:
                logger.warning("Cloned device %s auto-start failed: %s", new_id, start_err)
        log_bus.emit(cloned_config.protocol, "system", new_id, "device_cloned",
                     f"Device {new_name} cloned from {device_id}",
                     {"device_id": new_id, "source_device_id": device_id})
        resp = result.model_dump() if hasattr(result, 'model_dump') and callable(result.model_dump) else result
        resp["cloned_from"] = device_id
        return resp
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.exception("Failed to clone device %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to clone device: {e}") from e


# ---------------------------------------------------------------------------
# CSV batch import/export (must be before /devices/{device_id} route)
# ---------------------------------------------------------------------------



@router.get("/devices/export-csv")
async def export_devices_csv(protocol: str | None = None, _user: dict[str, Any] = Depends(require_viewer)):
    """Export all devices and their points as a CSV file.

    v1.18(Issue#38): 补全测点配置字段——generator_config（生成器参数 JSON）、
    gen_interval（生成周期）、deadband（死区），配合导入可完整还原测点。
    """
    engine = _get_engine()
    devices = engine.list_devices(protocol=protocol)
    output = _io.StringIO()
    writer = _csv.writer(output)
    writer.writerow(["device_id", "device_name", "protocol", "point_name", "address",
                     "data_type", "unit", "description", "access", "generator_type",
                     "min_value", "max_value", "fixed_value",
                     "generator_config", "gen_interval", "deadband",
                     "scale_factor", "scale_offset", "value_map"])
    for dev in devices:
        dev_id = getattr(dev, "id", "") if not isinstance(dev, dict) else dev.get("id", "")
        dev_name = getattr(dev, "name", "") if not isinstance(dev, dict) else dev.get("name", "")
        dev_proto = getattr(dev, "protocol", "") if not isinstance(dev, dict) else dev.get("protocol", "")
        # 配置字段必须取自 PointConfig（DeviceInfo.points 是 PointValue 展示值，
        # 无 address/data_type 等配置字段——此前导出的配置列全为空）
        cfg = engine.get_device_config(dev_id)
        for pt in (cfg.points if cfg else []):
            gen_cfg_str = json.dumps(pt.generator_config, ensure_ascii=False) if pt.generator_config else ""
            vm_str = json.dumps(pt.value_map, ensure_ascii=False) if pt.value_map else ""
            writer.writerow([
                dev_id, dev_name, dev_proto,
                pt.name, pt.address,
                pt.data_type.value if hasattr(pt.data_type, "value") else str(pt.data_type),
                pt.unit, pt.description, pt.access,
                pt.generator_type.value if hasattr(pt.generator_type, "value") else str(pt.generator_type),
                "" if pt.min_value is None else pt.min_value,
                "" if pt.max_value is None else pt.max_value,
                "" if pt.fixed_value is None else pt.fixed_value,
                gen_cfg_str, pt.gen_interval, pt.deadband,
                pt.scale_factor, pt.scale_offset, vm_str,
            ])
    content = output.getvalue()
    from fastapi.responses import Response
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=protoforge_devices.csv"},
    )


class CSVImportRequest(BaseModel):
    """Request body for CSV batch import."""
    csv_text: str = Field(..., description="CSV content with device/point definitions")
    protocol: str = Field(default="", description="Default protocol if not specified in CSV")
    auto_start: bool = Field(default=True, description="Automatically start devices after creation")
    on_existing: str = Field(
        default="merge",
        description=("设备已存在时的处理: "
                     "'merge' = 增量合并（同名测点全字段更新、新测点追加、既有点保留，v1.18 Issue#38）; "
                     "'error' = 报错跳过该设备（v1.17 及以前的行为）"),
    )


def _parse_csv_point(row: dict[str, Any]) -> dict[str, Any]:
    """单行 CSV → 测点字段 dict（v1.18 Issue#38: 全字段解析）。"""
    point = {
        "name": row.get("point_name", "").strip(),
        "address": row.get("address", "").strip(),
        "data_type": row.get("data_type", "float32").strip() or "float32",
        "unit": row.get("unit", "").strip(),
        "description": row.get("description", "").strip(),
        "access": row.get("access", "rw").strip() or "rw",
        "generator_type": row.get("generator_type", "fixed").strip() or "fixed",
    }
    min_str = row.get("min_value", "").strip()
    max_str = row.get("max_value", "").strip()
    if min_str:
        with contextlib.suppress(ValueError):
            point["min_value"] = float(min_str)
    if max_str:
        with contextlib.suppress(ValueError):
            point["max_value"] = float(max_str)
    fixed_str = row.get("fixed_value", "").strip()
    if fixed_str:
        try:
            point["fixed_value"] = float(fixed_str)
        except ValueError:
            point["fixed_value"] = fixed_str
    # v1.18(Issue#38): 生成器参数（JSON）/生成周期/死区
    gen_cfg_str = row.get("generator_config", "").strip()
    if gen_cfg_str:
        try:
            cfg = json.loads(gen_cfg_str)
            if isinstance(cfg, dict):
                point["generator_config"] = cfg
            else:
                logger.warning("CSV generator_config is not a JSON object, ignored: %s", gen_cfg_str[:100])
        except json.JSONDecodeError as e:
            logger.warning("CSV generator_config JSON parse failed (%s), ignored: %s", e, gen_cfg_str[:100])
    gi_str = row.get("gen_interval", "").strip()
    if gi_str:
        with contextlib.suppress(ValueError):
            point["gen_interval"] = float(gi_str)
    db_str = row.get("deadband", "").strip()
    if db_str:
        with contextlib.suppress(ValueError):
            point["deadband"] = float(db_str)
    # v1.19: 线性缩放（k/b）与位枚举值映射（JSON）
    sf_str = row.get("scale_factor", "").strip()
    if sf_str:
        with contextlib.suppress(ValueError):
            point["scale_factor"] = float(sf_str)
    so_str = row.get("scale_offset", "").strip()
    if so_str:
        with contextlib.suppress(ValueError):
            point["scale_offset"] = float(so_str)
    vm_str = row.get("value_map", "").strip()
    if vm_str:
        try:
            vm = json.loads(vm_str)
            if isinstance(vm, dict):
                point["value_map"] = vm
            else:
                logger.warning("CSV value_map is not a JSON object, ignored: %s", vm_str[:100])
        except json.JSONDecodeError as e:
            logger.warning("CSV value_map JSON parse failed (%s), ignored: %s", e, vm_str[:100])
    return point


def _merge_points_into_config(existing: DeviceConfig, csv_points: list[dict[str, Any]]) -> DeviceConfig:
    """Issue#38: CSV 点表增量合并到已有设备配置。

    按测点名 upsert：同名测点全字段更新（生成器/上下限/死区等）、新测点追加，
    未出现在 CSV 中的既有点保持不变。返回合并后的完整 DeviceConfig（含原
    protocol_config 等设备级配置）。
    """
    existing_by_name = {p.name: p for p in existing.points}
    for pt in csv_points:
        name = pt["name"]
        base = existing_by_name.get(name)
        if base is not None:
            existing_by_name[name] = base.model_copy(
                update={k: v for k, v in pt.items() if k != "name"})
        else:
            existing_by_name[name] = PointConfig(**pt)
    merged_points = list(existing_by_name.values())
    update_data = existing.model_copy(update={"points": merged_points})
    return DeviceConfig(**update_data.model_dump())


@router.post("/devices/import-csv")
async def import_devices_csv(req: CSVImportRequest, _user: dict[str, Any] = Depends(require_operator)):
    """Import devices and points from CSV text."""
    engine = _get_engine()
    db = _get_database()
    lines = req.csv_text.strip().splitlines()
    if not lines:
        raise HTTPException(status_code=400, detail="CSV content is empty")

    reader = _csv.DictReader(lines)
    required_cols = {"device_id", "device_name", "protocol", "point_name"}
    if not required_cols.issubset(set(reader.fieldnames or [])):
        raise HTTPException(status_code=400,
                            detail=f"CSV must contain columns: {', '.join(sorted(required_cols))}. "
                                   f"Found: {', '.join(reader.fieldnames or [])}")

    devices_data: dict[str, dict[str, Any]] = {}
    for row in reader:
        dev_id = row["device_id"].strip()
        if not dev_id:
            continue
        if dev_id not in devices_data:
            devices_data[dev_id] = {
                "id": dev_id,
                "name": row["device_name"].strip(),
                "protocol": row.get("protocol", "").strip() or req.protocol,
                "points": [],
            }
        devices_data[dev_id]["points"].append(_parse_csv_point(row))

    if not devices_data:
        raise HTTPException(status_code=400, detail="No valid device rows found in CSV")

    created = []
    updated = []
    errors = []
    for dev_id, dev_data in devices_data.items():
        try:
            # v1.18(Issue#38): 设备已存在时按 on_existing 策略处理
            existing_config = engine.get_device_config(dev_id)
            if existing_config is not None and req.on_existing == "merge":
                if existing_config.protocol != dev_data["protocol"]:
                    errors.append({"device_id": dev_id,
                                   "error": f"协议不一致（已有 {existing_config.protocol}，CSV 为 "
                                            f"{dev_data['protocol']}），增量合并要求协议相同"})
                    continue
                config = _merge_points_into_config(existing_config, dev_data["points"])
                # FIXED: 合并后同样做点位地址重叠检测（失败记入 errors，不中断其他设备）
                ensure_no_point_overlap(config.protocol, config.points)
                await engine.update_device(dev_id, config)
                if db is not None:
                    try:
                        await db.save_device(config)
                    except Exception as db_err:
                        logger.warning("Failed to save device %s to DB: %s", dev_id, db_err)
                new_names = {p["name"] for p in dev_data["points"]} - {p.name for p in existing_config.points}
                updated.append({"id": dev_id, "name": dev_data["name"],
                                "points_total": len(config.points),
                                "points_updated": len(dev_data["points"]) - len(new_names),
                                "points_added": len(new_names)})
                continue
            if existing_config is not None:
                raise ValueError(f"设备已存在: {dev_id}（on_existing={req.on_existing}，"
                                 f"如需增量合并请设 on_existing=merge）")
            config = DeviceConfig(**dev_data)
            # FIXED: 同设备点位地址重叠检测（失败记入 errors 列表，不中断其他设备导入）
            ensure_no_point_overlap(config.protocol, config.points)
            await engine.create_device(config)
            if db is not None:
                try:
                    await db.save_device(config)
                except Exception as db_err:
                    logger.warning("Failed to save device %s to DB: %s", dev_id, db_err)
            if req.auto_start:
                with contextlib.suppress(Exception):
                    await engine.start_device(config.id)
            created.append({"id": dev_id, "name": dev_data["name"], "points": len(dev_data["points"])})
        except Exception as e:
            errors.append({"device_id": dev_id, "error": str(e)})
            logger.warning("Failed to create device %s from CSV: %s", dev_id, e)

    await _trigger_webhook_safe("device_batch_imported", {"created": len(created), "errors": len(errors)})

    return {
        "status": "ok",
        "created": len(created),
        "updated": len(updated),
        "errors": len(errors),
        "devices": created,
        "updated_devices": updated,
        "error_details": errors,
    }


class PointTableImportRequest(BaseModel):
    """v1.7.0 点表导入请求：客户点表 Excel/CSV → 预览 → 建设备。"""
    content: str = Field(..., description="CSV/TSV 文本，或 base64 编码的 xlsx（format=excel）")
    file_format: str = Field(default="csv", description="csv | excel")
    protocol: str = Field(default="modbus_tcp", description="目标协议")
    device_id: str = Field(default="", description="目标设备 ID（留空自动生成）")
    device_name: str = Field(default="", description="设备名（留空用 '导入点表-<时间戳>'）")
    style_hint: str = Field(default="", description="强制指定地址风格（留空自动识别）")
    dry_run: bool = Field(default=True, description="true=仅返回预览（映射/冲突/警告），不建设备")
    auto_start: bool = Field(default=False, description="建设备后自动启动")
    generator_type: str = Field(default="fixed", description="导入点位的默认生成器类型")


@router.post("/devices/import-point-table")
async def import_point_table(req: PointTableImportRequest, _user: dict[str, Any] = Depends(require_operator)):
    """v1.7.0 点表导入：厂商地址风格自动识别 → 预览（dry_run）→ 建设备。

    dry_run=true 返回解析结果（风格统计/逐点映射/冲突/警告），前端向导据此
    交互确认；dry_run=false 按 DeviceConfig 落库（冲突存在时 422 拒绝）。
    """
    from protoforge.core.point_table import parse_point_table
    from protoforge.core.paths import app_root
    import time as _time

    try:
        parsed = parse_point_table(
            content=req.content,
            file_format=req.file_format,
            protocol=req.protocol,
            style_hint=req.style_hint,
        )
    except ImportError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    def _preview_payload() -> dict[str, Any]:
        return {
            "status": "preview",
            "ok": parsed.ok,
            "detected_styles": parsed.detected_styles,
            "style_counts": parsed.style_counts,
            "total_points": len(parsed.points),
            "points": [
                {
                    "row": p.row, "name": p.name, "address": p.address,
                    "data_type": p.data_type, "unit": p.unit,
                    "description": p.description, "access": p.access,
                    "style": p.style, "warnings": p.warnings,
                }
                for p in parsed.points
            ],
            "errors": parsed.errors,
            "warnings": parsed.warnings,
            "conflicts": parsed.conflicts,
            "duplicate_names": parsed.duplicate_names,
        }

    if req.dry_run:
        return _preview_payload()

    if parsed.errors:
        payload = _preview_payload()
        payload["status"] = "rejected"
        raise HTTPException(status_code=422, detail=payload)
    if parsed.conflicts:
        payload = _preview_payload()
        payload["status"] = "rejected"
        raise HTTPException(status_code=422, detail=payload)
    if not parsed.points:
        raise HTTPException(status_code=400, detail="点表为空：未解析到任何可导入的点位")

    engine = _get_engine()
    db = _get_database()
    device_id = req.device_id.strip() or f"imported-{int(_time.time())}"
    _validate_device_id(device_id)
    device_name = req.device_name.strip() or f"导入点表-{_time.strftime('%Y%m%d-%H%M%S')}"

    try:
        gt_raw = (req.generator_type or "fixed").strip()
        points = []
        for p in parsed.points:
            point = {
                "name": p.name,
                "address": p.address,
                "data_type": p.data_type,
                "unit": p.unit,
                "description": p.description,
                "access": p.access,
                "generator_type": gt_raw,
            }
            points.append(point)
        config = DeviceConfig(
            id=device_id,
            name=device_name,
            protocol=req.protocol,
            points=points,  # type: ignore[arg-type]
        )
        ensure_no_point_overlap(config.protocol, config.points)
        await engine.create_device(config)
        if db is not None:
            try:
                await db.save_device(config)
            except Exception as db_err:
                logger.warning("Failed to save imported device %s to DB: %s", device_id, db_err)
        if req.auto_start:
            with contextlib.suppress(Exception):
                await engine.start_device(config.id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"创建设备失败: {e}") from e

    await _trigger_webhook_safe("point_table_imported", {"device_id": device_id, "points": len(parsed.points)})
    payload = _preview_payload()
    payload.update({
        "status": "created",
        "device_id": device_id,
        "device_name": device_name,
    })
    return payload


@router.get("/devices/{device_id}")
async def get_device(device_id: str, _user: dict[str, Any] = Depends(require_viewer)):
    engine = _get_engine()
    try:
        # 设备详情和测点接口必须使用同一份实时数据。
        # engine.get_device() 内部调用 instance.read_all_points() 读取内存值，
        # 但 FINS 等协议的外部写入可能已经更新协议层内存，内存值未必同步。
        # 因此额外调用 read_device_points() 从协议服务器获取实时值。
        device = engine.get_device(device_id)
        device.points = await engine.read_device_points(device_id)
        # 把点位配置字段（address/data_type/generator 等）合并进运行时点位：
        # 纯运行时 PointValue 没有 address/generator，客户端 GET→修改→PUT 会把
        # 点位配置清空（联调实测：AB 设备 tag 地址被抹成点位名）。在 dict 层做
        # 加法合并，不影响只读 value/quality 的既有消费者。
        try:
            instance = engine.get_device_instance(device_id)
            cfg_by_name = {p.name: p for p in (instance.config.points if instance else [])}
            out = device.model_dump()
            for pv in out.get("points", []):
                cfg = cfg_by_name.get(pv.get("name"))
                if cfg is None:
                    continue
                pv.setdefault("address", getattr(cfg, "address", ""))
                pv.setdefault("data_type", str(getattr(cfg.data_type, "value", getattr(cfg, "data_type", "float32"))))
                pv.setdefault("unit", getattr(cfg, "unit", ""))
                pv.setdefault("description", getattr(cfg, "description", ""))
                pv.setdefault("access_mode", getattr(cfg, "access", "rw"))
                pv.setdefault("generator_type", str(getattr(cfg.generator_type, "value", getattr(cfg, "generator_type", "fixed"))))
                pv.setdefault("generator_config", getattr(cfg, "generator_config", {}) or {})
                pv.setdefault("gen_interval", getattr(cfg, "gen_interval", 0.0))
                if getattr(cfg, "fixed_value", None) is not None:
                    pv.setdefault("fixed_value", cfg.fixed_value)
                if getattr(cfg, "min_value", None) is not None:
                    pv.setdefault("min_value", cfg.min_value)
                if getattr(cfg, "max_value", None) is not None:
                    pv.setdefault("max_value", cfg.max_value)
                pv.setdefault("scale_factor", getattr(cfg, "scale_factor", 1.0))
                pv.setdefault("scale_offset", getattr(cfg, "scale_offset", 0.0))
                pv.setdefault("value_map", getattr(cfg, "value_map", {}) or {})
            return out
        except Exception:
            logger.debug("merge point config into device detail failed", exc_info=True)
        return device
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/devices/{device_id}/resolved-addresses")
async def get_resolved_addresses(device_id: str, _user: dict[str, Any] = Depends(require_viewer)):
    """各点位在客户端侧实际要访问的地址。

    Modbus → 寄存器区 + 0/1 基址双记法（4x100 / 40001，兼容上位机两种习惯）；
    OPC-UA → 设备启动后实际创建的 NodeId（解决"连上了却不知道读哪个 NodeId"的首分钟卡点）。
    """
    engine = _get_engine()
    try:
        device = engine.get_device(device_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    instance = engine.get_device_instance(device_id)
    points = list(instance.config.points) if instance else list(device.points)
    protocol = str(device.protocol)
    results: list[dict[str, Any]] = []
    if protocol.startswith("modbus"):
        from protoforge.protocols.modbus._common import parse_modbus_address, point_area, point_reg_count
        for p in points:
            entry: dict[str, Any] = {"name": p.name, "address": str(getattr(p, "address", "") or p.name)}
            try:
                reg_no, area = parse_modbus_address(entry["address"])
                if area == "auto":
                    # 裸数字地址按数据类型判区（与 server 存储规则一致）：bool → 线圈，其余 → 保持寄存器
                    area = point_area(p)
                prefix = {"holding": "4", "input": "3", "coil": "0", "discrete": "1"}.get(area)
                if prefix:
                    width = point_reg_count(p) if hasattr(p, "data_type") else 1
                    entry["area"] = area
                    entry["register"] = f"{prefix}x{reg_no}"
                    # 1 基 5 位记法：保持 40001-49999 / 输入 30001-39999 / 线圈 00001-09999 / 离散 10001-19999
                    entry["register_one_based"] = f"{prefix}{reg_no + 1:04d}"
                    if width > 1:
                        entry["register_span"] = f"{prefix}x{reg_no}~{prefix}x{reg_no + width - 1}"
                        entry["register_one_based_span"] = f"{prefix}{reg_no + 1:04d}~{prefix}{reg_no + width:04d}"
                    # display：0 基 / 1 基双记法，兼容上位机两种习惯
                    if width > 1:
                        entry["display"] = (f"{entry['register_span']}（1 基 {entry['register_one_based_span']}，"
                                            f"{area}，占 {width} 个寄存器）")
                    else:
                        entry["display"] = f"{entry['register']}（1 基 {entry['register_one_based']}，{area}）"
                else:
                    entry["display"] = entry["address"]
            except Exception:
                entry["display"] = entry["address"]  # 非标准地址写法：原样展示
            results.append(entry)
    elif protocol == "opcua":
        server = engine._protocol_servers.get("opcua") if hasattr(engine, "_protocol_servers") else None
        resolved = server.get_resolved_node_ids(device_id) if server is not None and hasattr(server, "get_resolved_node_ids") else {}
        for p in points:
            addr = str(getattr(p, "address", "") or p.name)
            nid = resolved.get(p.name)
            if not nid:
                # 设备未启动时的静态推断：与 start_device 的唯一化规则一致
                nid = addr if addr.startswith("ns=") else f"ns=2;s={device_id}.{p.name}"
            results.append({"name": p.name, "node_id": nid, "display": nid})
    else:
        for p in points:
            addr = str(getattr(p, "address", "") or p.name)
            results.append({"name": p.name, "address": addr, "display": addr})
    return {"protocol": protocol, "points": results}


@router.get("/devices/{device_id}/config")
async def get_device_config(device_id: str, _user: dict[str, Any] = Depends(require_viewer)):
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)

    if not instance:
        raise HTTPException(status_code=404, detail="Device not found")

    return instance.config


@router.get("/devices/{device_id}/connection-guide")
async def get_device_connection_guide(device_id: str, request: Request, _user: dict[str, Any] = Depends(require_viewer)):
    engine = _get_engine()
    device = engine.get_device(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    from protoforge.engine.defaults import PROTOCOL_USAGE, get_protocol_defaults
    from protoforge.integrations.edgelite import get_protoforge_host
    from protoforge.observability.messages import desc, get_lang_from_request
    lang = get_lang_from_request(request)
    usage = PROTOCOL_USAGE.get(device.protocol, {})
    defaults = get_protocol_defaults(device.protocol, lang=lang)
    config = {**defaults, **(device.protocol_config or {})}

    # 补充示例代码模板中需要的变量
    config.setdefault('device_id', device_id)
    config.setdefault('device_name', device.name)
    # HTTP REST 协议的 api_prefix：与 HttpSimulatorServer.create_device 默认值一致
    if device.protocol == 'http' and 'api_prefix' not in config:
        config['api_prefix'] = f'/api/{device_id}'

    # Replace 0.0.0.0 (server listen address) with actual reachable host
    if config.get("host") in ("0.0.0.0", ""):
        config["host"] = get_protoforge_host()

    # FIXED(用户实测): 指南必须展示协议服务器的实际运行端口和已注册 API 前缀，
    # 而非配置默认值 —— 用户实测 HTTP 设备指南 port 显示成管理界面端口(18080)、
    # api_prefix 显示成 /api/（缺设备路径），照着拼 URL 全部 404
    try:
        _server = engine.get_protocol_server(device.protocol)
        if _server and hasattr(_server, 'status') and _server.status.value == 'running':
            _running_port = _server.get_running_port() if hasattr(_server, 'get_running_port') else None
            if _running_port is not None:
                config["port"] = _running_port
            if device.protocol == 'http':
                _prefix = getattr(_server, '_device_prefixes', {}).get(device_id)
                if _prefix:
                    config["api_prefix"] = _prefix
    except Exception:
        logger.debug("读取协议服务器运行时端口/前缀失败", exc_info=True)

    # Docker 容器内部署时，自动探测到的 host 是容器内网 IP（如 172.17.x.x），
    # 宿主机/外部客户端无法直达，明确提示改用宿主机 IP + 端口映射
    host_warning = ""
    docker_port_hint = None
    from protoforge.core.netutils import in_docker as _in_docker
    if Path("/.dockerenv").exists() or os.environ.get("PROTOFORGE_IN_CONTAINER") or _in_docker():
        from protoforge.observability.messages import desc as _desc
        host_warning = _desc("guide.container_host_warning", lang, "")

    # FIXED(用户实测 v1.6.29): 容器内部署时给出可直接复制的端口发布参数片段，
    # 避免用户漏掉 -p 映射导致"Web 正常但协议端口连不上"（如 S7 未发布 102）
    if host_warning or _in_docker():
        _udp_only = {"bacnet", "fins", "coap"}          # 纯 UDP 协议
        _tcp_and_udp = {"gb28181"}                       # TCP+UDP 双栈协议
        _port = config.get("port")
        if isinstance(_port, int) and _port > 0:
            _proto = device.protocol
            if _proto in _udp_only:
                run_flags = f"-p {_port}:{_port}/udp"
                compose_line = f'- "{_port}:{_port}/udp"'
            elif _proto in _tcp_and_udp:
                run_flags = f"-p {_port}:{_port} -p {_port}:{_port}/udp"
                compose_line = f'- "{_port}:{_port}"\n#   - "{_port}:{_port}/udp"'
            else:
                run_flags = f"-p {_port}:{_port}"
                compose_line = f'- "{_port}:{_port}"'
            docker_port_hint = {
                "port": _port,
                "docker_run_flags": run_flags,
                "compose_line": compose_line,
                "protocol": _proto,
            }

    # Filter connection_info to only show relevant connection parameters
    _irrelevant_keys = {"display_name", "description", "icon", "config"}
    connection_info = {k: v for k, v in config.items() if k not in _irrelevant_keys and not isinstance(v, (dict, list))}

    # Check if protocol service is running
    protocol_status = None
    server = None
    try:
        server = engine.get_protocol_server(device.protocol)
        if server:
            protocol_status = server.status.value if hasattr(server.status, 'value') else str(server.status)
    except Exception as e:
        logger.debug("获取协议服务状态失败: %s", e)

    # FIXED(UX): GB28181 是"设备主动注册平台"模型——测点里的 online 是模拟数据生成器，
    # 与真实 SIP 注册状态无关（用户实测困惑点）。指南回带链路状态，前端直接展示"是否已注册"
    link_status = None
    if device.protocol == "gb28181" and server is not None and hasattr(server, "get_device_link_status"):
        try:
            link_status = server.get_device_link_status(device_id)
        except Exception:
            logger.debug("读取 GB28181 链路状态失败", exc_info=True)

    code_examples = {}

    if usage.get("code_examples"):
        for code_lang, code in usage["code_examples"].items():
            try:
                code_examples[code_lang] = code.format(**config)
            except KeyError:
                code_examples[code_lang] = code

    code_example = ""
    if code_examples:
        code_example = code_examples.get("python", list(code_examples.values())[0])
    elif usage.get("code_example"):
        try:
            code_example = usage["code_example"].format(**config)
        except KeyError:
            code_example = usage["code_example"]

    protocol = device.protocol
    return {
        "protocol": protocol,
        "device_id": device_id,
        "device_name": device.name,
        "mode": usage.get("mode", "server"),
        "mode_label": desc(f"protocol.{protocol}.usage.mode_label", lang, usage.get("mode_label", "")),
        "mode_desc": desc(f"protocol.{protocol}.usage.mode_desc", lang, usage.get("mode_desc", "")),
        "connect_hint": desc(f"protocol.{protocol}.usage.connect_hint", lang, usage.get("connect_hint", "")),
        "code_example": code_example,
        "code_examples": code_examples,
        "connection_info": connection_info,
        "protocol_status": protocol_status,
        "link_status": link_status,
        "host_warning": host_warning,
        "docker_port_hint": docker_port_hint,
    }


@router.delete("/devices")
async def delete_device_by_query(
    id: str = Query(..., description="Device id (raw, any characters — not routed through the path)"),
    _user: dict[str, Any] = Depends(require_operator),
):
    """FIXED(security): query 版删除——存量设备 ID 含 '/' 等字符时
    DELETE /devices/{device_id} 无法路由匹配（405），此入口用 query 参数
    传递任意 ID，确保僵尸设备可删。"""
    return await delete_device(id, _user)


@router.delete("/devices/{device_id}")
async def delete_device(device_id: str, _user: dict[str, Any] = Depends(require_operator)):
    engine = _get_engine()
    db = _get_database()
    log_bus = _get_log_bus()

    try:
        info = engine.get_device(device_id)
        referencing_scenarios = []
        for sid, sconfig in engine.get_all_scenario_configs().items():
            if any(d.id == device_id for d in sconfig.devices):
                referencing_scenarios.append(sid)
        if referencing_scenarios:
            raise HTTPException(
                status_code=409,
                detail=f"Device '{device_id}' is referenced by scenario(s): {', '.join(referencing_scenarios)}. Remove the device from the scenario first, or delete the scenario.",
            )
        await engine.remove_device(device_id)
        db_ok = True
        db_err_msg = ""
        try:
            if db is not None:
                await db.delete_device(device_id)
            else:
                db_ok = False
                db_err_msg = "Database not initialized"
        except Exception as db_err:
            db_ok = False
            db_err_msg = str(db_err)
            logger.exception("Failed to delete device %s from DB: %s", device_id, db_err)
        log_bus.emit(info.protocol, "system", device_id, "device_removed", f"Device {info.name} removed")
        resp = {"status": "ok"}
        if not db_ok:
            resp["_persistence_warning"] = f"Device deleted from memory, but DB deletion failed: {db_err_msg}. Device may reappear after restart."
        return resp
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.exception("Failed to delete device %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to delete device: {e}") from e


@router.put("/devices/{device_id}")
async def update_device(device_id: str, config: DeviceConfig, _user: dict[str, Any] = Depends(require_operator)):
    engine = _get_engine()
    db = _get_database()
    log_bus = _get_log_bus()

    try:
        # FIXED: 同设备点位地址重叠检测（ValueError 统一映射为 400，非设备不存在）
        ensure_no_point_overlap(config.protocol, config.points)
        result = await engine.update_device(device_id, config)
        db_ok = True
        db_err_msg = ""
        if db is not None:  # FIXED: 添加db空值检查，避免AttributeError
            try:
                await db.save_device(config)
            except Exception as db_err:
                db_ok = False
                db_err_msg = str(db_err)
                logger.exception("Failed to update device %s in DB: %s", device_id, db_err)
        log_bus.emit(config.protocol, "system", device_id, "device_updated", f"Device {config.name} updated")
        response = result.model_dump() if hasattr(result, 'model_dump') and callable(result.model_dump) else {"id": device_id, "name": config.name, "protocol": config.protocol}
        if not db_ok:
            response["_persistence_warning"] = f"Device updated in memory, but persistence failed: {db_err_msg}. Changes will be lost after restart."
        return response
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except ValueError as e:
        # FIXED: 区分设备不存在(404)与配置校验失败(400，如点位地址重叠)
        if engine.get_device_instance(device_id) is None:
            raise HTTPException(status_code=404, detail=str(e)) from e
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.exception("Failed to update device %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to update device: {e}") from e


@router.get("/devices/{device_id}/points")
async def get_device_points(device_id: str, _user: dict[str, Any] = Depends(require_viewer)):
    engine = _get_engine()

    try:
        points = await engine.read_device_points(device_id)
        instance = engine.get_device_instance(device_id)
        protocol_active = False
        master_status = None
        if instance:
            protocol_active = engine.is_protocol_running(instance.protocol)
            # v1.9.0 主站模式：拨出轮询状态（连通性/成功/失败/最后错误）
            server = engine._protocol_servers.get(instance.protocol)
            if server is not None and hasattr(server, "get_master_status"):
                try:
                    master_status = server.get_master_status(device_id)
                except Exception as e:
                    logger.debug("master_status read failed for %s: %s", device_id, e)
                    master_status = None
        return {
            "points": points,
            "protocol_active": protocol_active,
            "master_status": master_status,
        }
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.exception("Failed to read points for device %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to read device points: {e}") from e


@router.post("/devices/{device_id}/start")
async def start_device(device_id: str, _user: dict[str, Any] = Depends(require_operator)):
    engine = _get_engine()

    try:
        await engine.start_device(device_id)
        await _trigger_webhook_safe("device_online", {"device_id": device_id})
        return {"status": "ok"}
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.exception("Failed to start device %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to start device: {e}") from e


@router.post("/devices/{device_id}/stop")
async def stop_device(device_id: str, _user: dict[str, Any] = Depends(require_operator)):
    engine = _get_engine()
    try:
        await engine.stop_device(device_id)
        await _trigger_webhook_safe("device_offline", {"device_id": device_id})
        return {"status": "ok"}
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.exception("Failed to stop device %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to stop device: {e}") from e


@router.put("/devices/{device_id}/points/{point_name}")  # FIXED: 添加try-except保护
async def write_device_point(device_id: str, point_name: str, body: dict[str, Any] | None = None, _user: dict[str, Any] = Depends(require_operator)):
    engine = _get_engine()
    log_bus = _get_log_bus()
    value = body.get("value") if body else None
    if value is None:
        raise HTTPException(status_code=400, detail="Missing 'value' in request body")

    # FIXED: 拒绝嵌套对象/数组等不可写入的值类型
    if isinstance(value, (dict, list)):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid value type: expected scalar (number/bool/string), got {type(value).__name__}",
        )

    # FIXED-P1: 拒绝非有限浮点（inf/-inf/nan），后续 JSON 序列化（webhook/日志）会抛
    # "Out of range float values are not JSON compliant" 导致 500；且协议寄存器本身
    # 无法表示 inf/nan，写入无意义
    if isinstance(value, float) and not math.isfinite(value):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid value: {value} (inf/nan cannot be represented in protocol registers)",
        )

    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail="Device not found")

    # FIXED: 预检查设备状态、点位存在性和写入权限，提供有意义的错误信息
    from protoforge.engine.state_machine import DeviceState

    device_state = instance.device_state
    if device_state in (DeviceState.ERROR, DeviceState.MAINTENANCE, DeviceState.PROGRAM):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot write to device in {device_state.value} state",
        )

    # 检查点位是否存在和可写
    point_config = None
    for p in instance.points:
        if p.name == point_name:
            point_config = p
            break
    if point_config is None:
        raise HTTPException(status_code=404, detail=f"Point '{point_name}' not found on device '{device_id}'")
    if point_config.access not in ("w", "rw"):
        raise HTTPException(
            status_code=403,
            detail=f"Point '{point_name}' is read-only (access='{point_config.access}')",
        )

    # FIX: 按点位 data_type 归一写入值（bool 归一为 True/False、数值类型转换并钳制），
    # 不可表示的值直接 400 并给出明确原因 —— 修复 bool 点位写 11 原样入库、
    # 数值点位写 "true" 静默存字符串导致 UI 值与协议寄存器值不一致的问题
    dt = point_config.data_type.value if hasattr(point_config.data_type, 'value') else str(point_config.data_type)
    try:
        value = normalize_point_value(dt, value)
    except (ValueError, TypeError) as e:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid value for point '{point_name}' (data_type={dt}): {e}",
        ) from e

    try:
        success = await engine.write_device_point(device_id, point_name, value)
        if not success:
            raise HTTPException(status_code=400, detail="Write failed - protocol server rejected the write")
        log_bus.emit(instance.protocol if instance else "", "write", device_id, "point_write", f"Write {point_name}={value}", {"point": point_name, "value": value})
        await _trigger_webhook_safe("data_change", {"device_id": device_id, "point": point_name, "value": value})
        resp = {"status": "ok"}
        if instance:
            resp["protocol_active"] = engine.is_protocol_running(instance.protocol)
            if not resp["protocol_active"]:
                resp["warning"] = f"Protocol {instance.protocol} is not running - write only affects memory, not visible to external clients"
        return resp
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.exception("Write device point failed for %s/%s: %s", device_id, point_name, e)
        raise HTTPException(status_code=500, detail=f"Write device point failed: {e}") from e


# ===========================================================================
#  测点重置 API — 清除外部写入缓存，恢复生成器动态输出
# ===========================================================================

@router.post("/devices/{device_id}/points/{point_name}/force", response_model=dict)
async def force_device_point(
    device_id: str,
    point_name: str,
    body: dict[str, Any] = Body(...),
    _user: dict[str, Any] = Depends(require_operator),
):
    """调试 Force：把测点强制钉在固定值（value=null 释放，恢复生成器输出）。

    与普通写入的区别：Force 每 tick 重新施加，压过生成器输出，直到释放；
    状态在引擎重启后失效（属于临时调试态，不持久化）。
    """
    engine = _get_engine()
    try:
        engine.set_point_override(device_id, point_name, body.get("value"))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    forced = engine.get_point_overrides(device_id)
    return {
        "status": "ok",
        "forced": point_name in forced,
        "value": forced.get(point_name),
        "forced_points": forced,
    }


@router.get("/devices/{device_id}/forces", response_model=dict)
async def list_device_forces(device_id: str, _user: dict[str, Any] = Depends(require_viewer)):
    """列出设备当前被 Force 的测点及固定值。"""
    engine = _get_engine()
    if engine.get_device_instance(device_id) is None:
        raise HTTPException(status_code=404, detail=f"Device '{device_id}' not found")
    return {"device_id": device_id, "forced_points": engine.get_point_overrides(device_id)}


@router.post("/devices/{device_id}/points/{point_name}/reset", response_model=dict)
async def reset_device_point(device_id: str, point_name: str, _user: dict[str, Any] = Depends(require_operator)):
    """清除点位的外部写入缓存，恢复生成器动态输出。

    当用户通过 API 写入点位值后，该点位会被"冻结"在写入值上
    （模拟物理覆盖）。调用此接口可解除冻结，让生成器重新接管。
    """
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device '{device_id}' not found")

    server = engine.get_protocol_server(instance.protocol)
    if not server:
        raise HTTPException(status_code=404, detail=f"Protocol server '{instance.protocol}' not found")

    behavior = server._behaviors.get(device_id)
    if not behavior:
        raise HTTPException(status_code=404, detail=f"Behavior not found for device '{device_id}'")

    if hasattr(behavior, 'clear_written'):
        behavior.clear_written(point_name)
        instance.clear_written_points(point_name)  # FIX: 同步清除 DeviceInstance 的写入标记
        return {"status": "ok", "message": f"Point '{point_name}' reset - generator resumed"}
    else:
        instance.clear_written_points(point_name)
        return {"status": "ok", "message": f"Point '{point_name}' reset (no clear_written method)"}


@router.post("/devices/{device_id}/points/reset-all", response_model=dict)
async def reset_all_device_points(device_id: str, _user: dict[str, Any] = Depends(require_operator)):
    """清除设备所有点位的外部写入缓存，恢复全部生成器动态输出。"""
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device '{device_id}' not found")

    server = engine.get_protocol_server(instance.protocol)
    if not server:
        raise HTTPException(status_code=404, detail=f"Protocol server '{instance.protocol}' not found")

    behavior = server._behaviors.get(device_id)
    if not behavior:
        raise HTTPException(status_code=404, detail=f"Behavior not found for device '{device_id}'")

    if hasattr(behavior, 'clear_written'):
        behavior.clear_written()
        instance.clear_written_points()  # FIX: 同步清除 DeviceInstance 的全部写入标记
        return {"status": "ok", "message": "All points reset - generators resumed"}
    else:
        instance.clear_written_points()
        return {"status": "ok", "message": "All points reset (no clear_written method)"}


# ===========================================================================
#  故障注入 API
# ===========================================================================

class InjectFaultRequest(BaseModel):
    """注入故障请求。"""
    fault_type: str = Field(..., description="故障类型，如 sensor_drift, sensor_stuck, comm_loss 等")
    target: str = Field("*", description="目标点位名称，'*' 表示所有点位")
    duration: float = Field(-1, description="故障持续时间 (s)，-1 表示永久")
    severity: str = Field("medium", description="故障严重程度: low/medium/high/critical")
    parameters: dict[str, Any] = Field(default_factory=dict, description="故障参数")
    trigger_mode: str = Field("manual", description="触发模式: manual/random/scheduled/conditional")
    probability: float = Field(0.0, description="随机触发概率 (RANDOM 模式)")
    start_time: float | None = Field(None, description="定时触发时间戳 (SCHEDULED 模式)")
    description: str = Field("", description="故障描述")
    auto_activate: bool = Field(True, description="创建后是否自动激活")


@router.post("/devices/{device_id}/faults")
async def inject_device_fault(device_id: str, req: InjectFaultRequest, _user: dict[str, Any] = Depends(require_operator)):
    """注入故障到指定设备。"""
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")

    from protoforge.simulation.fault_injection import FaultConfig, FaultType, TriggerMode

    try:
        fault_type = FaultType(req.fault_type)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid fault type: {req.fault_type}. Valid types: {[t.value for t in FaultType]}",
        ) from None

    try:
        trigger_mode = TriggerMode(req.trigger_mode)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid trigger mode: {req.trigger_mode}. Valid modes: {[m.value for m in TriggerMode]}",
        ) from None

    params = dict(req.parameters)
    if req.duration != -1 and "duration" not in params:
        params["duration"] = req.duration

    config = FaultConfig(
        fault_type=fault_type,
        target_point=req.target,
        trigger_mode=trigger_mode,
        parameters=params,
        target_device=device_id,
        probability=req.probability,
        start_time=req.start_time,
        description=req.description or f"{fault_type.value} on {req.target}",
    )

    try:
        fault_id = instance.inject_fault(config)

        # FaultInjector 默认将故障添加为活跃状态。
        # 如果 auto_activate=False，需要显式停用。
        if not req.auto_activate:
            instance.deactivate_fault(fault_id)

        await _trigger_webhook_safe("fault.activated", {
            "device_id": device_id,
            "fault_id": fault_id,
            "fault_type": fault_type.value,
            "target_point": req.target,
        })

        logger.info("Fault injected: device=%s, fault_id=%s, type=%s", device_id, fault_id, fault_type.value)

        return {
            "fault_id": fault_id,
            "device_id": device_id,
            "fault_type": fault_type.value,
            "target": req.target,
            "severity": req.severity,
            "trigger_mode": trigger_mode.value,
            "active": req.auto_activate,
            "parameters": params,
        }
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except Exception as e:
        logger.exception("Failed to inject fault to device %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to inject fault: {e}") from e


@router.get("/devices/{device_id}/faults")
async def list_device_faults(
    device_id: str,
    active_only: bool = Query(False, description="仅返回活跃故障"),
    _user: dict[str, Any] = Depends(require_viewer),
):
    """列出设备上的故障。"""
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")

    try:
        faults = instance.get_active_faults() if active_only else instance.get_all_faults()
        return {
            "device_id": device_id,
            "faults": [f.to_dict() for f in faults],
            "count": len(faults),
        }
    except Exception as e:
        logger.exception("Failed to list faults for device %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to list device faults: {e}") from e


@router.delete("/devices/{device_id}/faults/{fault_id}")
async def remove_device_fault(device_id: str, fault_id: str, _user: dict[str, Any] = Depends(require_operator)):
    """移除指定故障。"""
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")

    try:
        success = instance.remove_fault(fault_id)
        if not success:
            raise HTTPException(status_code=404, detail=f"Fault not found: {fault_id}")

        await _trigger_webhook_safe("fault.deactivated", {
            "device_id": device_id,
            "fault_id": fault_id,
        })

        return {"status": "ok", "fault_id": fault_id, "device_id": device_id}
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except Exception as e:
        logger.exception("Failed to remove fault %s for %s: %s", fault_id, device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to remove fault: {e}") from e


@router.delete("/devices/{device_id}/faults")
async def clear_device_faults(device_id: str, _user: dict[str, Any] = Depends(require_operator)):
    """清除设备上的所有故障。"""
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")

    try:
        count = instance.clear_all_faults()
        await _trigger_webhook_safe("fault.cleared", {"device_id": device_id, "count": count})
        return {"status": "ok", "device_id": device_id, "cleared": count}
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except Exception as e:
        logger.exception("Failed to clear faults for device %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to clear faults: {e}") from e


# ===========================================================================
#  状态控制 API
# ===========================================================================

class StateTransitionRequest(BaseModel):
    """状态转换请求。"""
    event: str = Field(..., description="触发事件: start/stop/startup_complete/stop_complete/fault/reset/maintenance/maintenance_complete/program_mode/program_exit/device_failure")
    reason: str = Field("", description="转换原因")


@router.post("/devices/{device_id}/state/transition")
async def trigger_state_transition(
    device_id: str, req: StateTransitionRequest, _user: dict[str, Any] = Depends(require_operator),
):
    """触发设备状态转换。"""
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")

    try:
        old_state = instance.device_state.value
        success = instance.state_machine.trigger(req.event, reason=req.reason)

        if not success:
            raise HTTPException(
                status_code=409,
                detail=f"State transition '{req.event}' not allowed from state '{old_state}'",
            )

        new_state = instance.device_state.value
        log_bus = _get_log_bus()
        log_bus.emit(instance.protocol, "system", device_id, "state_transition",
                     f"State transition: {old_state} → {new_state} (event={req.event})",
                     {"event": req.event, "from": old_state, "to": new_state, "reason": req.reason})

        await _trigger_webhook_safe("device.state_changed", {
            "device_id": device_id,
            "event": req.event,
            "from_state": old_state,
            "to_state": new_state,
            "reason": req.reason,
        })

        return {
            "device_id": device_id,
            "event": req.event,
            "from_state": old_state,
            "to_state": new_state,
            "reason": req.reason,
        }
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except Exception as e:
        logger.exception("State transition failed for device %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"State transition failed: {e}") from e


@router.get("/devices/{device_id}/state")
async def get_device_state(device_id: str, _user: dict[str, Any] = Depends(require_viewer)):
    """获取设备当前状态。"""
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")

    try:
        return instance.get_state_info()
    except Exception as e:
        logger.exception("Failed to get device state for %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to get device state: {e}") from e


@router.get("/devices/{device_id}/state/history")
async def get_device_state_history(
    device_id: str,
    count: int = Query(50, ge=1, le=500, description="返回的历史记录数量"),
    _user: dict[str, Any] = Depends(require_viewer),
):
    """获取设备状态转换历史。"""
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")

    try:
        history = instance.get_state_history(count)  # FIXED: 避免重复调用两次 get_state_history
        return {
            "device_id": device_id,
            "history": history,
            "count": len(history),
        }
    except Exception as e:
        logger.exception("Failed to get state history for %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to get state history: {e}") from e


# ===========================================================================
#  控制回路 API
# ===========================================================================

class CreateControlLoopRequest(BaseModel):
    """创建控制回路请求。"""
    loop_id: str = Field(..., description="回路唯一标识")
    loop_type: str = Field("simple", description="回路类型: simple/cascade/feedforward")
    setpoint_point: str = Field("", description="设定值点位名")
    measurement_point: str = Field("", description="测量值点位名 (PV)")
    output_point: str = Field("", description="输出点位名 (CV)")
    pid_params: dict[str, float] = Field(
        default_factory=lambda: {"Kp": 1.0, "Ki": 0.1, "Kd": 0.01},
        description="PID 参数",
    )
    output_limit: list[float] = Field(
        [0.0, 100.0], description="输出限幅 [min, max]",
    )
    primary_loop_id: str | None = Field(None, description="主回路 ID (串级副回路用)")
    disturbance_point: str | None = Field(None, description="扰动量点位名 (前馈控制用)")
    feedforward_gain: float = Field(0.0, description="前馈补偿增益")
    enabled: bool = Field(True, description="是否启用此回路")
    auto_track: bool = Field(True, description="串级副回路无主回路输出时是否跟踪测量值")


@router.post("/devices/{device_id}/control-loops")
async def add_device_control_loop(
    device_id: str, req: CreateControlLoopRequest, _user: dict[str, Any] = Depends(require_operator),
):
    """添加控制回路到设备。"""
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")

    from protoforge.simulation.control_loop import ControlLoopConfig

    loop_data = req.model_dump()
    if loop_data.get("output_limit") and isinstance(loop_data["output_limit"], list):
        ol = loop_data["output_limit"]
        if len(ol) != 2:
            raise HTTPException(status_code=400, detail="output_limit must be a list of [min, max]")
        loop_data["output_limit"] = (float(ol[0]), float(ol[1]))

    try:
        config = ControlLoopConfig.from_dict(loop_data)
    except (KeyError, ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail=f"Invalid control loop config: {e}") from e

    try:
        loop_id = instance.add_control_loop(config)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to add control loop: {e}") from e

    logger.info("Control loop added: device=%s, loop_id=%s", device_id, loop_id)

    return {
        "status": "ok",
        "device_id": device_id,
        "loop_id": loop_id,
        "loop_type": config.loop_type,
    }


@router.delete("/devices/{device_id}/control-loops/{loop_id}")
async def remove_device_control_loop(
    device_id: str, loop_id: str, _user: dict[str, Any] = Depends(require_operator),
):
    """移除控制回路。"""
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")

    try:
        success = instance.remove_control_loop(loop_id)
        if not success:
            raise HTTPException(status_code=404, detail=f"Control loop not found: {loop_id}")

        logger.info("Control loop removed: device=%s, loop_id=%s", device_id, loop_id)

        return {"status": "ok", "device_id": device_id, "loop_id": loop_id}
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except Exception as e:
        logger.exception("Failed to remove control loop %s for %s: %s", loop_id, device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to remove control loop: {e}") from e


@router.get("/devices/{device_id}/control-loops")
async def list_device_control_loops(device_id: str, _user: dict[str, Any] = Depends(require_viewer)):
    """列出设备上的控制回路。

    返回控制回路数组（与 ``/devices/{device_id}/detail`` 的 ``control_loops`` 字段格式一致），
    每个元素为回路配置字典，并合并运行时状态信息（如存在）。
    """
    engine = _get_engine()
    instance = engine.get_device_instance(device_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")

    try:
        info = instance.get_control_loop_info()
        loops = list(info.get("loops", []))
        states = info.get("loop_states", {}) or {}
        # 将运行时状态合并进每个回路配置，保持数组结构以与 detail 接口一致
        for loop in loops:
            lid = loop.get("loop_id")
            if lid and lid in states:
                loop.update(states[lid])
        return loops
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except Exception as e:
        logger.exception("Failed to list control loops for %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to list control loops: {e}") from e


# ---------------------------------------------------------------------------
#  设备详情 & 网络仿真 & 时间序列 & 故障传播 API
# ---------------------------------------------------------------------------

@router.get("/devices/{device_id}/detail")
async def get_device_detail(device_id: str, _user: dict[str, Any] = Depends(require_viewer)):
    """获取设备详细信息，包含状态机、故障和控制回路信息。"""
    engine = _get_engine()
    try:
        return engine.get_device_detail(device_id)
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.exception("Failed to get device detail for %s: %s", device_id, e)
        raise HTTPException(status_code=500, detail=f"Failed to get device detail: {e}") from e


class ConfigureNetworkRequest(BaseModel):
    """配置网络仿真请求。"""
    profile: str | dict[str, Any] = Field(..., description="预定义名称或配置字典")
    enabled: bool = Field(True, description="是否启用")


@router.post("/network/configure")
async def configure_network(req: ConfigureNetworkRequest, _user: dict[str, Any] = Depends(require_operator)):
    """配置网络仿真参数。"""
    engine = _get_engine()
    try:
        engine.configure_network(req.profile, req.enabled)
        return {"status": "ok", "network_sim": engine.network_simulator.to_dict()}
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except (ValueError, KeyError) as e:
        raise HTTPException(status_code=400, detail=f"Invalid network configuration: {e}") from e
    except Exception as e:
        logger.exception("Failed to configure network: %s", e)
        raise HTTPException(status_code=500, detail=f"Failed to configure network: {e}") from e


@router.get("/network/status")
async def get_network_status(_user: dict[str, Any] = Depends(require_viewer)):
    """获取网络仿真状态。"""
    engine = _get_engine()
    try:
        return engine.network_simulator.to_dict()
    except Exception as e:
        logger.exception("Failed to get network status: %s", e)
        raise HTTPException(status_code=500, detail=f"Failed to get network status: {e}") from e


class AddFaultPropagationRuleRequest(BaseModel):
    """添加故障传播规则请求。"""
    source_point: str = Field(..., description="源点位名称")
    target_point: str = Field(..., description="目标点位名称")
    condition: str = Field(..., description='触发条件，如 ">80"')
    delay: float = Field(0.0, description="传播延迟 (s)")
    effect_type: str = Field("sensor_noise", description="衍生故障类型")
    effect_params: dict[str, Any] = Field(default_factory=dict, description="衍生故障参数")
    severity: str = Field("medium", description="衍生故障严重级别")
    duration: float = Field(-1.0, description="衍生故障持续时间 (s)")


@router.post("/faults/propagation/rules")
async def add_fault_propagation_rule(req: AddFaultPropagationRuleRequest, _user: dict[str, Any] = Depends(require_operator)):
    """添加故障传播规则。"""
    engine = _get_engine()
    try:
        idx = engine.fault_propagation.add_rule(
            source=req.source_point,
            target=req.target_point,
            condition=req.condition,
            delay=req.delay,
            effect_type=req.effect_type,
            effect_params=req.effect_params,
            severity=req.severity,
            duration=req.duration,
        )
        return {"status": "ok", "rule_index": idx}
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except (ValueError, KeyError) as e:
        raise HTTPException(status_code=400, detail=f"Invalid propagation rule: {e}") from e
    except Exception as e:
        logger.exception("Failed to add fault propagation rule: %s", e)
        raise HTTPException(status_code=500, detail=f"Failed to add fault propagation rule: {e}") from e


@router.get("/faults/propagation/rules")
async def list_fault_propagation_rules(_user: dict[str, Any] = Depends(require_viewer)):
    """列出故障传播规则。"""
    engine = _get_engine()
    try:
        return engine.fault_propagation.to_dict()
    except Exception as e:
        logger.exception("Failed to list fault propagation rules: %s", e)
        raise HTTPException(status_code=500, detail=f"Failed to list fault propagation rules: {e}") from e


@router.delete("/faults/propagation/rules/{index}")
async def remove_fault_propagation_rule(index: int, _user: dict[str, Any] = Depends(require_operator)):
    """移除故障传播规则。"""
    engine = _get_engine()
    try:
        success = engine.fault_propagation.remove_rule(index)
        if not success:
            raise HTTPException(status_code=404, detail=f"Propagation rule {index} not found")
        return {"status": "ok", "removed_index": index}
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except Exception as e:
        logger.exception("Failed to remove fault propagation rule %s: %s", index, e)
        raise HTTPException(status_code=500, detail=f"Failed to remove fault propagation rule: {e}") from e


class AddTimeSeriesPatternRequest(BaseModel):
    """添加时间序列模式请求。"""
    point_name: str = Field(..., description="点位名称")
    pattern_type: str = Field("daily", description="模式类型: daily/weekly/seasonal/batch/aging/composite")
    production_value: float = Field(80.0, description="生产时段目标值")
    standby_value: float = Field(20.0, description="待机时段目标值")
    base_value: float = Field(100.0, description="基准值")
    work_start_hour: int = Field(8, description="工作开始小时")
    work_end_hour: int = Field(18, description="工作结束小时")
    weekend_production: bool = Field(False, description="周末是否生产")
    seasonal_amplitude: float = Field(0.2, description="季节性波动幅度")
    aging_rate: float = Field(0.02, description="老化速率")
    offset_mode: bool = Field(False, description="偏移模式")


@router.post("/timeseries/patterns")
async def add_timeseries_pattern(req: AddTimeSeriesPatternRequest, _user: dict[str, Any] = Depends(require_operator)):
    """添加时间序列模式。"""
    engine = _get_engine()
    from protoforge.simulation.timeseries import TimeSeriesPattern
    try:
        pattern = TimeSeriesPattern(
            pattern_type=req.pattern_type,
            production_value=req.production_value,
            standby_value=req.standby_value,
            base_value=req.base_value,
            work_start_hour=req.work_start_hour,
            work_end_hour=req.work_end_hour,
            weekend_production=req.weekend_production,
            seasonal_amplitude=req.seasonal_amplitude,
            aging_rate=req.aging_rate,
            offset_mode=req.offset_mode,
        )
        engine.timeseries_manager.add_pattern(req.point_name, pattern)
        return {"status": "ok", "point_name": req.point_name, "pattern_type": req.pattern_type}
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except (ValueError, KeyError) as e:
        raise HTTPException(status_code=400, detail=f"Invalid time series pattern: {e}") from e
    except Exception as e:
        logger.exception("Failed to add time series pattern: %s", e)
        raise HTTPException(status_code=500, detail=f"Failed to add time series pattern: {e}") from e


@router.get("/timeseries/patterns")
async def list_timeseries_patterns(_user: dict[str, Any] = Depends(require_viewer)):
    """列出所有时间序列模式。"""
    engine = _get_engine()
    try:
        return engine.timeseries_manager.to_dict()
    except Exception as e:
        logger.exception("Failed to list time series patterns: %s", e)
        raise HTTPException(status_code=500, detail=f"Failed to list time series patterns: {e}") from e


@router.delete("/timeseries/patterns/{point_name}")
async def remove_timeseries_pattern(point_name: str, _user: dict[str, Any] = Depends(require_operator)):
    """移除时间序列模式。"""
    engine = _get_engine()
    try:
        success = engine.timeseries_manager.remove_pattern(point_name)
        if not success:
            raise HTTPException(status_code=404, detail=f"Pattern for point '{point_name}' not found")
        return {"status": "ok", "removed_point": point_name}
    except HTTPException:
        raise  # FIXED: 防止 HTTPException 被 except Exception 吞掉重新包装为 500
    except Exception as e:
        logger.exception("Failed to remove time series pattern %s: %s", point_name, e)
        raise HTTPException(status_code=500, detail=f"Failed to remove time series pattern: {e}") from e

