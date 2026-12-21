# Docker Hub Overview — copy-paste source

> 目标页：hub.docker.com/r/suoten/protoforge → Manage Repository → Overview → Edit。
> 当前已贴一版（正确）；下面是排版优化版（命令块换行修复），可选替换。

````markdown
ProtoForge — open-source (MIT) industrial protocol simulator.

**One laptop = 39 industrial devices. Zero hardware.**

Spin up 39 protocol devices in Docker: Modbus TCP/RTU, Siemens S7, OPC-UA, IEC 104/61850, DNP3, BACnet, FANUC FOCAS, GB28181 and more — 138+ device templates, 9 fault injections, record & replay, CI test engine, and an MCP server so Claude/Cursor can drive the whole lab.

## Quick start

```bash
docker run -d --name protoforge -p 8000:8000 -e PROTOFORGE_ADMIN_PASSWORD=admin -v protoforge-data:/app/data suoten/protoforge:latest
```

- Web UI: http://localhost:8000 (admin / admin)
- Modbus TCP endpoint: localhost:5020 (devices pre-running)
- MCP server (AI): `protoforge mcp` — listed in the official MCP Registry as `io.github.suoten/protoforge`

## Links

- GitHub: https://github.com/suoten/ProtoForge
- MCP quickstart: https://github.com/suoten/ProtoForge/blob/master/MCP_QUICKSTART.md
- English docs: https://github.com/suoten/ProtoForge/tree/master/docs/en
- PyPI: `pip install "protoforge-sim[mcp]"`

Zero hardware for SCADA / gateway / collector testing.
````

## 使用步骤

1. 打开 https://hub.docker.com/r/suoten/protoforge → 右上 **Manage Repository**
2. 左侧 **Overview** → **Edit**
3. 全选删除现有内容，粘贴上面 ```` 代码块内的全部内容（不含最外层 ```` 标记）
4. **Update** 保存
