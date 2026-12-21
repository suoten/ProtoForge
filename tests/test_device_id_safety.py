"""FIXED(security): 设备 ID 字符安全——回归测试。

背景（实测缺陷）：设备 ID 'device<script>alert(1)</script>' 创建成功后，
DELETE /api/v1/devices/{device_id} 因 Starlette 解码后路径含 '/' 无法匹配
单段 path param 返回 405，设备成为 API/UI 均无法删除的僵尸设备。

修复：
1. 创建/克隆/导入入口校验 ID 为 URL 安全字符（RFC3986 unreserved）
2. 新增 DELETE /api/v1/devices?id=<raw>（query 版），任意字符可删
"""
import pytest
from httpx import AsyncClient

from protoforge.api.v1.device_routes import _DEVICE_ID_RE, _validate_device_id

GOOD_IDS = ["dev-1", "power_meter", "PM-500.v2", "A~B", "a" * 64]
BAD_IDS = [
    "device<script>alert(1)</script>",  # 实测僵尸设备 ID
    "a/b",
    "a b",
    "a?b=1",
    "a#frag",
    "a%20b",
    "日本語",
]


@pytest.mark.parametrize("device_id", GOOD_IDS)
def test_validate_accepts_url_safe_ids(device_id):
    _validate_device_id(device_id)  # must not raise


@pytest.mark.parametrize("device_id", BAD_IDS)
def test_validate_rejects_unsafe_ids(device_id):
    with pytest.raises(Exception) as ei:
        _validate_device_id(device_id)
    assert "400" in str(ei.value) or "characters not allowed" in str(ei.value)


def _device_payload(device_id: str) -> dict:
    return {
        "id": device_id,
        "name": "safety-test",
        "protocol": "modbus_tcp",
        "points": [
            {"name": "temperature", "address": "0", "data_type": "float32",
             "unit": "C", "generator_type": "random", "min_value": 15.0, "max_value": 35.0},
        ],
    }


@pytest.mark.asyncio
async def test_create_rejects_unsafe_id(client: AsyncClient):
    resp = await client.post("/api/v1/devices", json=_device_payload("a<b"))
    assert resp.status_code == 400
    assert "characters not allowed" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_create_rejects_xss_payload_id(client: AsyncClient):
    resp = await client.post("/api/v1/devices", json=_device_payload("device<script>alert(1)</script>"))
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_query_delete_works_for_any_id(client: AsyncClient):
    """query 版删除对合法 ID 可用（不再走 path 拼接）。"""
    resp = await client.post("/api/v1/devices", json=_device_payload("safety-query-del"))
    assert resp.status_code == 200
    resp = await client.delete("/api/v1/devices", params={"id": "safety-query-del"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_path_delete_404_not_405_for_normal_id(client: AsyncClient):
    """path 版对不存在设备应 404（路由匹配成功）——防止再次出现 405 形态回归。"""
    resp = await client.delete("/api/v1/devices/definitely-not-exists")
    assert resp.status_code == 404


def test_device_id_regex_no_slash_leak():
    """根因回归：解码后含 '/' 的值绝不能通过白名单。"""
    for evil in ("a%2Fb", "a%2fb"):
        assert not _DEVICE_ID_RE.match(evil)
