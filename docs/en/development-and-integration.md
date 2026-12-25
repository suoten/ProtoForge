> [← Back to README](../../README.md) · [完整中文文档 / Full Chinese docs](../../README_zh-CN.md)

# Development & Integration

## 🧭 Addressing Philosophy Comparison (read before choosing a protocol)

Different protocols have completely different notions of "address". Choose a protocol based on what your master/client speaks:

| Protocol | Addressing Method | Address Format Examples | "Tag" Support |
|------|---------|-------------|-----------|
| Modbus TCP/RTU | Register area + offset | `HR100` (holding register), `C10` (coil), the `40001` notation | ❌ Pure address-based addressing |
| Siemens S7 | DB number + byte offset | `DB1.DBX0.0`, `DB1.DBW2`, `DB1.DBD4` | ❌ Symbol table is parsed offline in TIA Portal; only absolute addresses online |
| Rockwell AB (EtherNet/IP) | **CIP symbolic addressing (Tag)** | Data point address = tag name, e.g. `TEST_FLOAT` | ✅ Clients read/write directly by tag name |
| OPC-UA | **Node NodeID** | `MyNode01`, `ns=2;s=MyNode01`, `ns=3;i=100` | ✅ The node is the tag |

> **AB protocol supports CIP Tag communication**: the address of a device data point is the CIP tag name, and its data type maps to the CIP type (BOOL/INT/DINT/REAL). Clients such as Kepware, FactoryTalk, pylogix, and the EtherNet/IP driver of Inovance HMIs can read/write directly by tag name. Verified clients: **Kepware (ControlLogix Ethernet), pylogix, pycomm3, HSL, Inovance InoTouchPad (EtherNet/IP driver), Modbus Poll**.

### OPC-UA Custom Node Guide

Each data point of an OPC-UA device = one custom node. **The data point's address is its NodeID**, in one of four formats:

| Address Format | Actually Registered NodeID |
|---------|------|
| `ns=2;s=MyNode01` | Registered **as-is** as `ns=2;s=MyNode01` (use this full form if you want name-based access) |
| `ns=3;i=100` | Registered **as-is** as `ns=3;i=100` |
| `MyNode01` | Registered as `ns=<index>;s=<device ID>.MyNode01` (a prefix is added automatically to prevent conflicts across devices — see the note below) |
| `100` | Registered as `ns=<index>;s=<device ID>.100` (same as above) |

> ⚠️ **Important (Gitee issue #IK4U2U)**: addresses without the `ns=` prefix are automatically rewritten to `ns=<index>;s=<device ID>.<point name>` to avoid NodeID conflicts between multiple devices — clients should access nodes using the actual NodeID copied via **Device Management → "Resolve Address"** in one click, or explicitly write the full `ns=X;s=Y` form in the point address (this form is registered as-is).

- The namespace URI can be customized in the device's advanced configuration (default `protoforge`); clients distinguish devices by namespace;
- Data types map to OPC-UA types (FLOAT32→Float, BOOL→Boolean, INT16→Int16, string→String);
- Certificates: if `certificate_path`/`private_key_path` are left empty, a **self-signed certificate** is generated automatically at startup (`~/.protoforge/opcua_certs`) — the client only needs to trust it on first connection; setting `security_policy` to `Basic256Sha256` and `security_mode` to `SignAndEncrypt` enables encrypted communication;
- Client verification: connect with UaExpert (free) and log in anonymously to browse all custom nodes.

***

## 🔗 EdgeLite Gateway Integration

ProtoForge can automatically register simulated devices to the [EdgeLite](https://github.com/suoten/EdgeLiteGateway) IoT gateway — the same experience as filling in the "upper-level SIP server address" for GB28181:

```
GB28181: fill sip_server_addr in the device protocol_config → auto-register to the GB28181 platform
EdgeLite: fill edgelite_url in the device protocol_config → auto-register to the EdgeLite gateway
```

**Usage**: when creating a device, just fill in the EdgeLite gateway address in the protocol configuration:

| Field                 | Description             | Example                     |
| ------------------- | ------------- | --------------------------- |
| `edgelite_url`      | EdgeLite gateway address | `http://192.168.1.200:8100` |
| `edgelite_username` | Username           | `admin`                     |
| `edgelite_password` | Password            | `admin123`                  |

> If left empty, nothing is pushed — normal use of ProtoForge is unaffected. See [INTEGRATION.md](../../INTEGRATION.md) for details.

### 🔌 EdgeLite One-Command Joint Deployment (Recommended)

Don't want to configure two systems manually? ProtoForge provides `docker-compose.joint.yml` — **one command starts ProtoForge + EdgeLite + MQTT + InfluxDB together**, ready for out-of-the-box integration testing.

#### Step 1: Prepare the configuration file

```bash
# Copy the environment variable template
cp .env.joint.example .env.joint

# Open .env.joint in an editor and change every change_me_* entry to your own password
# Key items to change:
#   PROTOFORGE_ADMIN_PASSWORD=your strong password
#   PROTOFORGE_JWT_SECRET=random string of at least 32 characters
#   EDGELITE_ADMIN_PASSWORD=your strong password
#   SECRET_KEY=random string of at least 32 characters
```

> 💡 You can generate the JWT secret with: `python -c "import secrets; print(secrets.token_urlsafe(32))"`

#### Step 2: Start with one command

```bash
docker compose -f docker-compose.joint.yml --env-file .env.joint up -d
```

Wait about 30 seconds for all services to become ready, then:

- **ProtoForge UI**: http://localhost:8000 (log in with the `PROTOFORGE_ADMIN_PASSWORD` from `.env.joint`)
- **EdgeLite UI**: http://localhost:8081 (log in with the `EDGELITE_ADMIN_PASSWORD` from `.env.joint`)

#### Step 3: Verify the integration

1. Open ProtoForge (http://localhost:8000), create a Modbus device, and fill in the protocol configuration:
   ```
   edgelite_url: http://edgelite:8100
   edgelite_username: admin
   edgelite_password: (the EDGELITE_ADMIN_PASSWORD you set in .env.joint)
   ```
2. Start the device's Modbus protocol — ProtoForge pushes the device to EdgeLite automatically
3. Open EdgeLite (http://localhost:8081) — the just-pushed device appears in the device list, collecting data in real time

> 🔍 You can also call ProtoForge's API to verify the whole pipeline in one shot:
> ```bash
> curl -X POST http://localhost:8000/api/v1/edgelite/verify-pipeline \
>   -H "Authorization: Bearer <your-token>" \
>   -H "Content-Type: application/json" \
>   -d '{"device_id": "your-device-id", "auto_fix": true}'
> ```
> A `{"ok": true}` response means all four steps — authentication → registration → connection → collection — passed.

#### 📋 Port Mapping Table

After joint deployment, the following ports are in use (adjust them in `.env.joint` if needed):

| Service | Port | Description |
|------|------|------|
| ProtoForge Web/API | 8000 | Main UI + REST API |
| ProtoForge Modbus TCP | 5020 | Modbus simulated devices |
| ProtoForge OPC-UA | 4840 | OPC-UA simulated devices |
| ProtoForge MQTT | 1883 | MQTT simulated devices |
| ProtoForge HTTP | 18080 | HTTP Webhook simulation |
| EdgeLite Web/API | 8081 | EdgeLite admin UI (avoids ProtoForge's 18080) |
| EdgeLite MQTT | 1884 | EdgeLite MQTT service (avoids ProtoForge's 1883) |
| InfluxDB | 8086 | Time-series database |

#### 🛠 Troubleshooting FAQ

**Q: Startup error / can't connect to a protocol port — what to do first?**
A: Run the self-check command `protoforge doctor` (or `python -m protoforge doctor`) first — it checks port occupancy, privileged ports, dependency integrity, data directory writability, and container network topology item by item, and gives fix suggestions. Attaching the output of `protoforge doctor --json` when filing an issue greatly speeds up diagnosis.

**Q: Port already in use at startup?**
A: Check whether another local service occupies the ports above. On Windows use `netstat -ano | findstr :8000`, on Linux use `lsof -i:8000`. Port mappings can be changed in `.env.joint`.

**Q: The pushed device doesn't show up in the EdgeLite device list?**
A: ① Confirm that `edgelite_url` in the device protocol configuration is `http://edgelite:8100` (the in-container network name), not `localhost`; ② Call the `verify-pipeline` API in ProtoForge to see which step fails; ③ Check the EdgeLite logs with `docker compose -f docker-compose.joint.yml logs edgelite`.

**Q: The integration API returns 401?**
A: The EdgeLite password doesn't match. Make sure `edgelite_password` in the device configuration matches `EDGELITE_ADMIN_PASSWORD` in `.env.joint`. EdgeLite may require a password change on first login — after changing it, update the ProtoForge device configuration to match.

**Q: How to stop the joint deployment?**
A: `docker compose -f docker-compose.joint.yml down` (adding `-v` also deletes data volumes — use with caution).

***

## 🐛 Development & Debugging

ProtoForge has built-in **real-time protocol debug logs** to help you quickly pinpoint communication issues during development:

1. Open **Debug Logs** in the left sidebar menu
2. Watch all protocol messages sent and received in real time (WebSocket push, zero latency)
3. Filter by protocol (view only GB28181 / Modbus / MQTT...)
4. Filter by direction (← received / → sent / system)
5. Keyword search (search "error", "register", "invite"...)
6. Click any log entry → view the full detail information
7. Pause the log stream → analyze a specific message carefully
8. Export as JSON → for offline analysis or sharing

***

## 🖥 Frontend Development

```bash
cd web
npm install
npm run dev     # dev server (hot reload)
npm run build   # production build → web/dist/
```

***

## 🧪 Testing

```bash
# Run all unit tests
python -m pytest tests/ -v

# Run tests and generate a coverage report
python -m pytest tests/ -v --cov=protoforge --cov-report=html
```

***

## 📐 Project Structure

```
ProtoForge/
├── protoforge/                # Python backend package
│   ├── api/v1/               # REST API endpoints
│   │   ├── common.py         # Unified response format and exception handling
│   │   ├── rate_limit.py     # API rate-limiting middleware
│   │   ├── router.py         # API routing
│   │   ├── test_plan_routes.py # Test plan API
│   │   └── compliance_routes.py # Compliance testing API
│   ├── core/                 # Core engines
│   │   ├── engine.py         # Simulation engine (device/scenario scheduling)
│   │   ├── auth.py           # JWT authentication and bcrypt password hashing
│   │   ├── audit.py          # Operation audit log
│   │   ├── edgelite.py       # EdgeLite gateway integration
│   │   ├── device.py         # Device instances
│   │   ├── scenario.py       # Scenario rule engine
│   │   ├── testing.py        # Testing framework (14 assertion types)
│   │   ├── forward.py        # Data forwarding
│   │   ├── recorder.py       # Protocol record & replay (with encryption)
│   │   ├── failover.py       # Failover management
│   │   ├── webhook.py        # Webhook notification system
│   │   └── metrics.py        # Prometheus metrics
│   ├── grpc/                 # gRPC remote management interface
│   │   ├── protoforge.proto  # Protobuf definitions
│   │   └── server.py         # gRPC server implementation
│   ├── config.py             # Configuration management
│   ├── db/                   # Database layer (SQLite + PostgreSQL)
│   ├── models/               # Data models
│   ├── protocols/            # 35 slave/device server implementations + master/ master implementations
│   ├── testing/              # IoT testing platform (plans/execution/compliance)
│   ├── sdk/                  # Python SDK (sync/async)
│   └── templates/            # 140+ device templates (JSON)
├── sdk/                       # Multi-language SDKs
│   ├── java/                 # Java SDK
│   ├── go/                   # Go SDK
│   └── csharp/               # C# SDK
├── web/                       # Vue3 frontend
│   ├── e2e/                  # Playwright E2E tests (31 items, all passing)
│   └── src/
│       ├── views/            # Page components (incl. TestPlans/Compliance)
│       ├── App.vue           # Main layout (incl. i18n)
│       ├── i18n.js           # i18n framework (Chinese & English)
│       ├── api.js            # API calls
│       └── main.js           # Entry point
├── k8s/                       # Kubernetes deployment
│   ├── deployment.yaml       # ProtoForge + PostgreSQL
│   ├── ingress.yaml          # Ingress (WebSocket support)
│   └── secrets.yaml          # Secret configuration
├── tests/                     # Test cases
├── migrations/                # Alembic database migrations
├── grafana/                   # Grafana dashboard templates
├── Dockerfile
├── docker-compose.yml
└── pyproject.toml             # Project configuration and dependencies
```

***

## 🔒 Security Notes

ProtoForge has multiple layers of security built in:

- **Password security**: passwords are stored with the bcrypt algorithm, automatically salted, and resistant to rainbow-table attacks
- **JWT authentication**: access tokens are valid for 30 minutes, with refresh tokens for renewal
- **Login protection**: accounts are locked for 5 minutes after 5 consecutive failed logins, preventing brute-force attacks
- **API rate limiting**: 100 requests/minute for normal endpoints, 10 requests/minute for authentication endpoints
- **Key management**: the JWT secret can be configured via environment variable; if unset, a random secret is generated automatically

Before deploying to production, be sure to read [SECURITY.md](../../SECURITY.md) and complete the security hardening.

#### RBAC Roles & Permissions

| Role       | Permissions          | Accessible Endpoints             |
| ---------- | ------------- | ------------------ |
| `admin`    | System administrator with full permissions  | All endpoints + user management + system settings |
| `operator` | Operations staff, can manage devices and protocols | CRUD on devices/protocols/scenarios/forwarding/recordings |
| `user`     | Regular user, can run tests    | Read operations + CRUD on test cases/suites  |
| `viewer`   | Read-only user, can view data only   | All GET endpoints          |

#### Protocol Security Notes

| Protocol            | Authentication         | Encryption        | Notes                                |
| ------------- | ------------ | ----------- | --------------------------------- |
| HTTP          | ✅ JWT + RBAC | ✅ HTTPS     | API endpoints are fully protected by authentication                     |
| Modbus TCP    | ❌ None          | ❌ None         | The protocol itself has no authentication mechanism; network isolation recommended                  |
| OPC-UA        | ⚠️ Configurable       | ⚠️ Configurable      | Supports Sign/SignAndEncrypt modes; not enabled by default in templates |
| MQTT          | ⚠️ Configurable       | ⚠️ Configurable      | Supports username/password authentication; not enabled by default in templates                |
| GB28181       | ⚠️ Digest    | ⚠️ Configurable SRTP | SIP supports Digest authentication; RTP streams can enable SRTP encryption |
| S7/MC/FINS/AB | ❌ None          | ❌ None         | Industrial protocols typically rely on access control at the PLC side                |
| BACnet        | ❌ None          | ❌ None         | BACnet/IP has no built-in authentication               |

> ⚠️ Protocol security limitations in the simulation match those of real devices. For production deployments, protect the protocol ports with a firewall, VPN, or network isolation.

#### Protocol Security Enhancements

| Protocol      | Security Feature                      | Configuration                                                                  |
| ------- | ------------------------- | --------------------------------------------------------------------- |
| OPC-UA  | ✅ Automatic certificate generation (RSA-2048, valid for 10 years) | Generated automatically when `security_mode=Sign`; or specify `certificate_path`/`private_key_path` |
| MQTT    | ✅ TLS encrypted channel                | Configure `tls_enabled=true` + `tls_cert_path`/`tls_key_path`                |
| GB28181 | ✅ SRTP encrypted transport               | Configure `srtp_enabled=true`                                                |
| Record & replay    | ✅ Encrypted message storage                  | Enable via `recorder.set_encryption_key("your-key")`                       |

***

## 💾 Database Backup and Restore

```bash
# Export a full backup (devices/scenarios/templates/tests/users/recordings/audit logs)
curl -H "Authorization: Bearer $TOKEN" \
  http://localhost:8000/api/v1/backup -o backup.json

# Restore a backup
curl -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d @backup.json \
  http://localhost:8000/api/v1/backup/restore
```

> The backup file is standard JSON, suitable for version control, diff comparison, and cross-environment migration.
