> [← Back to README](../../README.md) · [完整中文文档 / Full Chinese docs](../../README_zh-CN.md)

## ⚙️ Configuration

All configuration items can be modified in the `.env` file, or directly on the **System Settings** page in the web UI.

```bash
# Example .env file
PROTOFORGE_HOST=0.0.0.0          # Web service listen address
PROTOFORGE_PORT=8000             # Web service port
PROTOFORGE_DB_PATH=data/protoforge.db  # Database path (SQLite or PostgreSQL)
PROTOFORGE_JWT_SECRET=           # JWT secret (leave empty to auto-generate; recommended to set in production)
PROTOFORGE_ADMIN_PASSWORD=admin  # Admin password (a random password is generated if unset — always set a strong password in production!)
PROTOFORGE_DEMO_MODE=false       # Demo mode
PROTOFORGE_LOG_LEVEL=info        # Log level
PROTOFORGE_GRPC_PORT=0           # gRPC port (0 = disabled; set to 50051 to enable)

# Protocol ports (restart the corresponding protocol after changing for the change to take effect)
PROTOFORGE_MODBUS_TCP_PORT=5020
PROTOFORGE_OPCUA_PORT=4840
PROTOFORGE_MQTT_PORT=1883
PROTOFORGE_HTTP_PORT=18080
PROTOFORGE_GB28181_PORT=5060
```

#### Port Reference

| Port  | Service         | Description                                         |
| ----- | --------------- | --------------------------------------------------- |
| 8000  | Web API + Frontend | Main service port; open this port in your browser |
| 5020  | Modbus TCP      | Industrial standard communication protocol          |
| 4840  | OPC-UA          | Unified Architecture protocol (requires `[opcua]`)  |
| 1883  | MQTT            | IoT messaging protocol (requires `[mqtt]`)          |
| 18080 | HTTP            | RESTful API simulation                              |
| 5060  | GB28181         | Chinese national standard for video surveillance (TCP + UDP) |
| 47808 | BACnet          | Building automation protocol (UDP, requires `[bacnet]`) |
| 102   | Siemens S7      | Siemens PLC protocol (requires `[s7]`)              |
| 5000  | Mitsubishi MC   | Mitsubishi PLC SLMP protocol                        |
| 9600  | Omron FINS      | Omron PLC FINS protocol                             |
| 44818 | Rockwell AB     | Rockwell EtherNet/IP                                |
| 51340 | OPC-DA          | OPC Classic Data Access                             |
| 8193  | FANUC FOCAS     | FANUC CNC data acquisition                          |
| 7878  | MTConnect       | Machine-tool data interoperability standard         |
| 1701  | Mettler-Toledo  | Weighing instrument protocol                        |
| 34964 | PROFINET IO     | PI organization real-time industrial Ethernet protocol |
| 34980 | EtherCAT        | Beckhoff real-time industrial Ethernet protocol     |
| 2404  | IEC 60870-5-104 | Power telecontrol protocol (SCADA)                  |
| 102   | IEC 61850       | Substation automation standard (MMS)                |
| 5683  | CoAP            | Constrained IoT application protocol (UDP)          |
| 7400  | DDS             | Data Distribution Service (pub/sub)                 |
| 50051 | gRPC            | Remote management interface (disabled by default; set `GRPC_PORT=50051` to enable) |

#### Database Configuration

**SQLite (default, suitable for development and single-node deployments):**

```bash
PROTOFORGE_DB_PATH=data/protoforge.db
```

**PostgreSQL (recommended for production):**

```bash
# Install PostgreSQL support
pip install -e ".[postgres]"

# Configure the connection string
PROTOFORGE_DB_PATH=postgresql://user:password@localhost:5432/protoforge
```

***

## 🔔 Webhook Notifications and Alert Rules

ProtoForge ships with a built-in webhook notification and alert reaction rule system, enabling event-driven automation.

**Webhook notification system**:

```bash
# Create a webhook
POST /api/v1/webhooks
{
  "name": "Alert Notification",
  "url": "https://your-server.com/webhook",
  "events": ["rule_triggered", "device_error"],
  "secret": "your-hmac-secret"   # Optional; enables the HMAC-SHA256 webhook signature
}

# Verify the signature (receiver side)
# Header X-ProtoForge-Signature = HMAC-SHA256(secret, body)
```

| Feature | Description                                        |
| ------- | -------------------------------------------------- |
| Event subscription | Filter by event type; wildcard `*` supported |
| HMAC signature | `X-ProtoForge-Signature` header prevents spoofing |
| Async queue | 5,000-message buffer with batch sending          |
| Test endpoint | `POST /webhooks/{id}/test` sends a test message |

**Alert reaction rules**:

```bash
# Create an alert rule
POST /api/v1/integration/alarm-rules
{
  "source_device_id": "device-001",
  "severity": "critical",
  "action": "stop_device"       # stop_device / inject_fault / adjust_generator
}
```

| Action             | Description                                            |
| ------------------ | ------------------------------------------------------ |
| `stop_device`      | Automatically stops the device that triggered the alert |
| `inject_fault`     | Injects a fault into the device                        |
| `adjust_generator` | Adjusts data generator parameters                      |

***

## 🔄 Upgrade Guide

**Upgrade steps**:

```bash
# 1. Back up data
curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/backup -o backup.json

# 2. Pull the latest code
git pull origin main

# 3. Update dependencies
pip install -e ".[all]"

# 4. Run database migrations
protoforge migrate

# 5. Rebuild the frontend (if there are updates)
cd web && npm install && npm run build && cd ..

# 6. Restart the service
protoforge run
```

**Rollback**:

```bash
# Roll the database back to the previous version
alembic downgrade -1

# Restore the data backup
curl -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d @backup.json \
  http://localhost:8000/api/v1/backup/restore
```

***

## ☸️ Kubernetes Deployment

**Option 1: Use the K8s YAML files directly**

```bash
# 1. Create the Secret (change the passwords!)
kubectl apply -f k8s/secrets.yaml

# 2. Deploy the app + PostgreSQL
kubectl apply -f k8s/deployment.yaml

# 3. Configure Ingress (optional)
kubectl apply -f k8s/ingress.yaml
```

***

## 🔄 Failover

Configure primary/standby mode for automatic failover:

```bash
# Primary node
PROTOFORGE_FAILOVER_ROLE=primary
PROTOFORGE_FAILOVER_PRIMARY=http://primary:8000
PROTOFORGE_FAILOVER_STANDBY=http://standby:8000
PROTOFORGE_FAILOVER_INTERVAL=10  # Health check interval (seconds)

# Standby node
PROTOFORGE_FAILOVER_ROLE=standby
PROTOFORGE_FAILOVER_PRIMARY=http://primary:8000
PROTOFORGE_FAILOVER_STANDBY=http://standby:8000
```

**How it works**:

1. The standby node periodically checks the primary node's `/health` endpoint
2. After 3 consecutive failed checks, the standby node is automatically promoted to primary
3. Promotion triggers callback notifications (custom callbacks can be registered)
4. When the original primary recovers, it can be manually demoted to standby

***

## 📊 Competitor Comparison

### ProtoForge vs Similar Tools

| Feature | ProtoForge | Modbus Slave/Poll | Kepware | Node-RED Mock | Real PLC |
| ---- | ---------- | ----------------- | ------- | ------------- | -------- |
| **Number of protocols** | 39 | Modbus only | 150+ (paid drivers required) | MQTT/HTTP only | Single vendor |
| **Open source & free** | ✅ MIT | ❌ Paid | ❌ Commercial | ✅ But self-built | ❌ |
| **Multi-protocol simulation at once** | ✅ All 39 simultaneously | ❌ | ✅ (drivers must be purchased) | ❌ | ❌ |
| **Web management UI** | ✅ Out of the box | ❌ Desktop software | ✅ | ❌ | Vendor-specific |
| **Device template library** | ✅ 140+ templates | ❌ Manual configuration | ✅ | ❌ | — |
| **Bulk device generation** | ✅ 100 devices in one click | ❌ | ✅ (paid) | ❌ | ❌ |
| **Data generators** | ✅ 5 types (random/sine/increment/ramp/fixed) | ❌ Manual value editing | ❌ | ✅ Basic | ✅ Real data |
| **Exception code simulation** | ✅ Device status mapped to exception codes | ❌ | ❌ | ❌ | ✅ |
| **Write support** | ✅ Full read/write | ✅ | ✅ | ❌ | ✅ |
| **Docker deployment** | ✅ Up in 30 seconds | ❌ | ❌ | ✅ | ❌ |
| **ARM/Raspberry Pi** | ✅ Supported | ❌ | ❌ | ✅ | — |
| **Chinese language support** | ✅ Bilingual | ❌ | ❌ | ❌ | — |
| **Cost** | **Free** | $69+ | $1,500+/driver | Free | $500+ |

> 💡 **ProtoForge's unique value**: simulate devices across 39 protocols simultaneously on a single machine, at zero hardware cost. It is not a replacement for real PLCs — it lets you develop, test, and integrate even when you **don't have the hardware**.

### Protocol Conformance Notes

ProtoForge strictly follows industrial protocol standards, so your data-acquisition programs can switch to real devices seamlessly:

| Protocol | Standard followed | Exception codes / error handling |
| ---- | -------- | -------------- |
| **Modbus TCP/RTU** | Modbus Application Protocol v1.1b3 | Full exception codes: 0x01 Illegal Function, 0x02 Illegal Data Address, 0x03 Illegal Data Value, 0x04 Slave Device Failure, 0x05 Acknowledge, 0x06 Slave Device Busy, 0x0A Gateway Target Device Failed to Respond |
| **Siemens S7** | S7 Communication (ISO-on-TCP, RFC1006) | SZL request/response and error frames fully supported |
| **Omron FINS** | FINS/TCP (CV-mode commands) | EndCode error codes returned in full |
| **Mitsubishi MC** | SLMP 3E/4E frame formats | Subheader 0x5000, big-endian read/write |
| **OPC-UA** | OPC 1.05 Part 6: Mappings | NodeId/QualifiedName/DataValue fully supported |
| **IEC 60870-5-104** | IEC 60870-5-104 (TI/CI/CD and other ASDUs) | APDU/APCI frames and IOA addresses in full |
| **MQTT** | MQTT 3.1.1 (5.0 scheduled) | QoS 0/1/2, Retain, Last Will |
| **BACnet** | BACnet/IP (ASHRAE 135) | ReadProperty/WriteProperty services |

> 💡 **Device status → exception code mapping**: ProtoForge simulates device running states (stop/error/starting/stopping/maintenance/program) that automatically map to the corresponding protocol's exception codes — just like real devices returning errors when they fail. For example, a Modbus device in the `error` state returns exception code `0x04` (Slave Device Failure).

### Interoperability Test Matrix (verified on real third-party clients)

> More than "supports the protocol": each combination of "independent third-party client ↔ ProtoForge server" has been tested one by one, and **only actually tested combinations are marked**.
> Re-run with a single command: `python -X utf8 scripts/interop_check.py` (all ports auto-assigned by the OS).
> Results: **[docs/interop-matrix.md](docs/interop-matrix.md)** — pymodbus 3.12 × Modbus TCP (3/3 ✅) · asyncua 2.2 × OPC UA (3/3 ✅) · amqtt × MQTT (2/2 ✅) · python-snap7 × S7 (connection ✅, block-read compatibility fix in progress)

***

## 📋 Open Source vs Enterprise Edition Feature Comparison

| Feature | Open Source (MIT) | Enterprise |
| ---- | ----------- | ------ |
| **Number of protocols** | All 39 supported (35 slave/device simulation + 4 masters) | 39 + custom protocols |
| **Device templates** | 140+ templates | 140+ + industry-specific templates |
| **Simultaneously simulated devices** | Unlimited | Unlimited |
| **Web management UI** | ✅ Full features | ✅ + brand customization |
| **API** | ✅ Full REST API | ✅ + gRPC bulk API |
| **Python SDK** | ✅ Sync + async | ✅ + Java/Go SDKs |
| **Docker deployment** | ✅ | ✅ + Helm/K8s Operator (🚧 Operator planned) |
| **ARM support** | ✅ | ✅ |
| **CSV import/export** | ✅ | ✅ |
| **Test plans** | ✅ | ✅ + CI/CD plugins |
| **Compliance checks** | ✅ | ✅ + industry standard packs (🚧 planned) |
| **SSO / LDAP** | ❌ | 🚧 Planned |
| **Multi-tenancy** | ❌ | 🚧 Planned |
| **Audit logging** | ✅ Basic (full operation trail) | ✅ + retention policies and compliance export (🚧 planned) |
| **SLA support** | ❌ | ✅ 7×24 |
| **Professional services** | Community support | Dedicated technical account manager |

> 💡 **The open source edition is free forever**: the ProtoForge open source edition includes all core features, with no feature limits, device count limits, or protocol limits. The enterprise edition adds organization-level management capabilities and professional service support.
>
> 🚧 **Delivery status note**: enterprise capabilities marked "🚧 Planned" have not yet been released and are on the Roadmap (to be delivered with the first enterprise module release). This comparison table only commits to **released** features; enterprise pricing and cooperation are subject to the actual feature list at the time of signing.
