# MCP Quickstart — from zero to Claude reading a register in 5 minutes

ProtoForge ships a built-in MCP server (`protoforge mcp`, 24 tools) that lets
Claude Desktop, Cursor or any MCP client drive the simulator in natural
language: create devices, read/write points, inject faults, run assertions.

Officially listed in the MCP Registry: `io.github.suoten/protoforge`.

## 1. Start the simulator

```bash
# either Docker
docker run -d --name protoforge -p 8000:8000 -e PROTOFORGE_ADMIN_PASSWORD=admin -v protoforge-data:/app/data suoten/protoforge:latest

# or pip
pip install "protoforge-sim[mcp]"
protoforge demo            # boots all protocol cores + sample devices
```

## 2. Register the MCP server in your client

**Claude Desktop** — add to `claude_desktop_config.json`:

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

> Windows note: use the full path to `protoforge.exe` if the bare command is
> not on the client's PATH (e.g. `C:\\Python312\\Scripts\\protoforge.exe`).

**Cursor** — add the same block to `~/.cursor/mcp.json` (MCP settings → Add
new global MCP server).

Restart the client. You should see `protoforge` with 24 tools.

## 3. Ask Claude to drive it

Try these prompts, in order:

```
Use ProtoForge to create a three-phase power meter and show me its live values.
```

```
Write 475.5 to the voltage_a point of that meter, then read it back.
```

```
Now flip the device's word order and tell me what a Modbus client would see.
```

The demo GIF on the repo front page shows exactly this flow, captured live.

## 4. Verify from a real Modbus client (optional)

The simulated device listens on real sockets — point pymodbus/Kepware/Node-RED
at `localhost:5020` (slave id shown by the tool) and read the same registers.

## Troubleshooting

- `protoforge: command not found` in the MCP client → use the full interpreter
  path, or `python -m protoforge mcp ...` as the command.
- Tools return connection errors → check the simulator is up:
  `curl http://localhost:8000/health`.
- Auth failed → the MCP server logs in with `admin`/`admin` by default; pass
  `--username/--password` or env `PROTOFORGE_MCP_PASSWORD` if you changed it.
