# ProtoForge Agent Skills / MCP 配置流程

把 ProtoForge 变成 AI 助手（WorkBuddy / Claude / Cursor / ChatGPT）可调用的
"虚拟工业设备实验室"。两条路线任选：**Skill（教 AI 什么时候用、怎么用）**
和 **MCP（给 AI 实际的操作工具）**，推荐两个一起装。

---

## 路线一：Skill（SKILL.md，教 AI 调用）

`skills/protoforge/SKILL.md` 是 [Agent Skills](https://github.com/anthropics/skills)
标准格式，WorkBuddy、Claude 等支持 Skills 的客户端通用。

**安装步骤**：

1. 下载本仓库的 `skills/protoforge/` 目录（或整个仓库）
2. 放入客户端的 Skills 目录：
   - WorkBuddy：设置 → Skills → 导入（选择 `protoforge` 文件夹或 SKILL.md）
   - Claude Desktop/Claude Code：放入其 Skills 目录后重启
3. 重启客户端，对 AI 说"用 ProtoForge 建一台三相电能表看看实时值"即可验证

> Skill 告诉 AI「何时用 ProtoForge、启动命令、24 个 MCP 工具清单、
> 常见配方（word order 验证、CI 门禁、比例联动）和踩坑要点」。

---

## 路线二：MCP Server（给 AI 真正的操作工具）

### 1. 启动仿真平台（一次性）

```bash
# 方式 A：pip（推荐，自带 MCP 支持）
pip install "protoforge-sim[mcp]"
protoforge demo     # 一条命令拉起全部协议核 + 示例设备，Web UI: http://localhost:8000

# 方式 B：Docker
docker run -d --name protoforge -p 8000:8000 -e PROTOFORGE_ADMIN_PASSWORD=admin -v protoforge-data:/app/data suoten/protoforge:latest
```

### 2. 注册 MCP Server 到客户端

**WorkBuddy / Claude Code（一行命令）**：

```bash
claude mcp add --scope user protoforge-mcp -- uvx "protoforge-sim[mcp]"
```

**Claude Desktop / Cursor / 其他 MCP 客户端**（编辑 mcp 配置）：

```json
{
  "mcpServers": {
    "protoforge": {
      "command": "protoforge",
      "args": ["mcp", "--server", "http://localhost:8000"]
    }
  }
}
```

> Windows 提示：若 `protoforge` 命令不在 PATH，用完整路径
> （如 `C:\Python312\Scripts\protoforge.exe`）。

### 3. 验证

重启客户端后应看到 `protoforge`（27 个工具）。依次试这三句：

```
用 ProtoForge 建一台三相电能表，给我看实时值
把 voltage_a 写成 475.5 再读回来
把 word order 反过来，告诉我 Modbus 客户端会读到什么
```

---

## 常见问题

| 现象 | 处理 |
|---|---|
| 客户端里看不到 protoforge 工具 | 检查 `protoforge demo` 是否还在运行；Windows 用 protoforge.exe 完整路径 |
| Kepware 读 Float 是乱数（如 -2.9E-013） | 设备配置里把 Word Order 改成 `little`（CDAB），详见 docs/COMPATIBILITY.md |
| 多台 S7 设备客户端只连到其中一台 | rack/slot 需唯一，v1.21.1+ 冲突时自动顺延并打日志 |
| MCP 官方收录标识 | `io.github.suoten/protoforge`（Official MCP Registry） |

## 相关文档

- [MCP_QUICKSTART.md](../MCP_QUICKSTART.md) — MCP 5 分钟上手（英文）
- [docs/COMPATIBILITY.md](../docs/COMPATIBILITY.md) — 客户端兼容性实测列表
- [examples/scenarios/demo-dosing.json](../examples/scenarios/demo-dosing.json) — 水厂加药比例联动示例场景
