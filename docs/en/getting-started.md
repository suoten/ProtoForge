# Getting Started — first device running in 5 minutes

> Prerequisite: any deployment method above is running and
> <http://localhost:8000> opens in your browser.
>
> 🌐 **Don't want to install?** Try the live demo: <https://protoforge.jjtt.net/>
> (user `admin`, password `Protoforge123`).

## 5 steps

1. **Log in** — default account is `admin`. The password depends on how you deployed:
   - **`quickstart.bat` / `docker-compose.simple.yml` / `protoforge demo`**: password is `admin`
   - **`protoforge run` (production mode)**: a random password is generated on first start — see the `Admin:` line in the startup banner, or open `data/.admin_password`
   - **Docker**: check `docker logs protoforge` for the `Admin:` line (if compose sets `PROTOFORGE_ADMIN_PASSWORD`, that one wins)
   - **401 on login?** see [troubleshooting](troubleshooting.md)
2. **Start protocols** — sidebar → **Protocol Services** → **Start All**
3. **Create a device** — sidebar → **Templates** → pick one → name it → create
4. **See live data** — Devices → click a device's **Data Points** → watch values tick
5. **Run tests** — sidebar → **Testing** → **Run all tests**

> ⚠️ **Blank page?** Docker: check `docker logs protoforge`. Source install:
> `cd web && npm install && npm run build`, then restart the backend.

## Admin password: how it actually works

Priority from highest to lowest:

1. `.env` → `PROTOFORGE_ADMIN_PASSWORD=xxx`: set it and it becomes the login
   password; it is also synced into `data/.admin_password` on startup
   (the file always shows the effective password).
2. Not set → the password in `data/.admin_password` is used (randomly
   generated on first start, **stable across restarts**). Docker: inside the
   container at `/app/data/.admin_password`
   (`docker exec protoforge cat /app/data/.admin_password`).
3. Production: always set a strong password via (1).

**Login fails (`Invalid username or password`)?**

1. Open `data/.admin_password`, copy the password (watch out for trailing
   whitespace/newline).
2. Still failing → pin it: add `PROTOFORGE_ADMIN_PASSWORD=<new>` to `.env`
   (`-e` for docker) and restart.
3. Locked out after failed attempts → wait 5 minutes or restart the service.

## Next steps

- Connect a real client: the device's Modbus TCP endpoint is `localhost:5020`
  (ports per protocol are shown on the Protocol Services page).
- Drive everything from Claude/Cursor: [MCP guide](mcp.md).
- Scripted point automation (auto-write, force, fault injection): see the
  full [user guide](../USER_GUIDE.md) (中文).
