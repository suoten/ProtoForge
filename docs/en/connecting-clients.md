> [← Back to README](../../README.md) · [完整中文文档 / Full Chinese docs](../../README_zh-CN.md)

# 🔗 Connecting to Third-Party Systems

### What is ProtoForge? — the one-sentence version

> **ProtoForge is a "virtual device factory". It starts standard protocol servers (Modbus TCP Server, OPC-UA Server, S7 Server, …); any software that can speak those protocols connects to it directly — no adaptation layer or special SDK required.**

### Integration architecture diagram

```
              ┌─────────────────────────────────────────────┐
              │        ProtoForge (simulation side)         │
              │                                             │
              │  Modbus TCP Server   ←─ port 5020           │
              │  OPC-UA Server       ←─ port 4840           │
              │  S7 Server           ←─ port 102            │
              │  MQTT Broker         ←─ port 1883           │
              │  HTTP Server         ←─ port 18080          │
              │  GB28181 SIP         ←─ port 5060           │
              │  ... (35 protocol servers + 4 masters)      │
              └──────────────────────┬──────────────────────┘
                                     │ standard TCP/UDP protocol traffic
                                     │ (identical to a real device)
         ┌─────────────┬─────────────┼─────────────┬─────────────┐
         ▼             ▼             ▼             ▼             ▼
   ┌───────────┐ ┌───────────┐ ┌───────────┐ ┌───────────┐ ┌───────────┐
   │ EdgeLite  │ │ Kepware   │ │ Node-RED  │ │ Ignition  │ │ Your own  │
   │ gateway   │ │ gateway   │ │           │ │ SCADA     │ │ program   │
   │           │ │           │ │           │ │           │ │ (pymodbus │
   │           │ │           │ │           │ │           │ │  etc.)    │
   └───────────┘ └───────────┘ └───────────┘ └───────────┘ └───────────┘
     auto-reg     manual cfg    manual cfg    manual cfg    direct conn
```

### Three ways to integrate

| Approach | Best for | How |
|------|---------|--------|
| **① Direct connection** (recommended) | You have your own acquisition program or gateway | Once ProtoForge's protocol services are running, your program simply connects as a client to the matching port (e.g. pymodbus to 5020) |
| **② EdgeLite auto-registration** | You use EdgeLite as your gateway | Fill in `edgelite_url` in the device configuration; ProtoForge automatically pushes the device configuration to EdgeLite — no manual setup needed |
| **③ Manual configuration on standard gateways** | You use Kepware/Node-RED/Ignition or another third-party gateway | Add the device manually in the gateway, with the address set to ProtoForge's IP and port (e.g. `127.0.0.1:5020`) |

### Method ①: Direct connection (most universal)

Once ProtoForge's protocol services are running, any protocol client can connect directly. **No extra configuration is required on the ProtoForge side.**

```python
# Python — connect to a ProtoForge Modbus TCP simulated device with pymodbus
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("127.0.0.1", port=5020)
client.connect()
result = client.read_holding_registers(address=100, count=2, device_id=1)
print(f"Temperature: {result.registers}")
```

```javascript
// Node.js — connect to a ProtoForge simulated MQTT device with the mqtt library
import mqtt from 'mqtt'
const client = mqtt.connect('mqtt://127.0.0.1:1883')
client.on('message', (topic, message) => {
  console.log(`${topic}: ${message.toString()}`)
})
client.subscribe('sensor/temperature')
```

> ⚠️ **MQTT connection notes**
>
> - **Get the roles straight first**: ProtoForge's MQTT protocol service is a **simulated Broker (server)**, not a client that connects out to an external server. The `host/port` in the advanced configuration is **the address and port ProtoForge itself listens on** (set `host` to `0.0.0.0` to listen on all network interfaces), **not the EMQX address** — filling in an external server IP will make the bind fail and the service won't start.
> - **Want to publish device data to your own EMQX/Mosquitto/Aliyun IoT?** No need to touch the protocol service's host/port — fill in "Custom MQTT server" (`server_host` / `server_port`, with optional authentication username/password) in the **device protocol configuration**; the device will then connect as an MQTT client and publish its data.
> - The built-in MQTT Broker supports **MQTT 3.1.1 only**, **not MQTT 5.0**. When connecting with MQTTX or similar clients, manually set **Protocol Version** to `3.1.1` in the connection settings (the 5.0 default will fail to connect — the most common pitfall).
> - Once authentication is enabled, clients must provide a username and password; `auth_users` supports multiple accounts, formatted as JSON: `{"user1":"pass1"}`. Leave it empty to fall back to the single-account configuration.
> - **Roles in the other protocols**: for Modbus / S7 / OPC-UA / IEC104 and similar protocols, the simulated device is likewise "the server being accessed" (your master/gateway connects to the device); there is no "device calls out and reports" semantics. If you need to push these devices' data to your own HTTP server, use the platform's data forwarding feature. GB28181 simulated devices, by contrast, actively register to the SIP platform you configure.

### 📍 PLC address mapping — down to every data point

Every data point in ProtoForge is bound to a **concrete PLC protocol address**. Your SCADA/HMI software or gateway reads exactly that address — just like reading a real PLC.

#### Address formats per protocol

| Protocol | Address format | Example | Notes |
| ---- | ------- | ---- | ---- |
| **Modbus TCP/RTU** | Register offset (numeric) | `address: "0"` | Register 40001 (holding register); `"2"` = 40003. **Boolean (bool) points automatically land in the coil area (0xxxxx)**: the master reads coils with function code 01 and writes them with 05; bool points are not visible when reading holding registers (FC03) |
| **Siemens S7** | DB number.type+offset | `address: "DB1.DBD2"` | DB 1, D = double word, offset 2 bytes; `DBX` = bit, `DBW` = word |
| **Omron FINS** | Area+address | `address: "DM100"` | DM area address 100; `CIO0` = CIO area address 0 |
| **Mitsubishi MC** | Device letter+address | `address: "D100"` | D register 100; `M0` = auxiliary relay 0 |
| **OPC-UA** | Node ID | `address: "ns=2;s=Temperature"` | Namespace 2, node name Temperature |
| **IEC 60870-5-104** | ASDU address | `address: "1"` | IOA (Information Object Address) = 1 |

#### Full example: smart water meter template (Modbus TCP)

Data point definition in the device template:

```json
{
  "name": "total_flow",
  "address": "0",           // ← Modbus register 40001
  "data_type": "float32",
  "unit": "m³",
  "generator_type": "increment",
  "min_value": 0,
  "max_value": 999999
}
```

Your acquisition program reads it like this:

```python
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("127.0.0.1", port=5020)
client.connect()

# Read total_flow (address=0 → register 40001, float32 occupies 2 registers)
result = client.read_holding_registers(address=0, count=2, slave_id=1)
# Parse float32
value = struct.unpack('>f', struct.pack('>HH', *result.registers))[0]
print(f"Total flow: {value} m³")

# Read instant_flow (address=2 → register 40003)
result = client.read_holding_registers(address=2, count=2, slave_id=1)
# Parse float32 the same way
```

#### Full example: Siemens S7-1200 template

```json
{
  "name": "temperature",
  "address": "DB1.DBD2",     // ← DB 1, double word, offset 2
  "data_type": "real",
  "unit": "°C"
}
```

Read it with snap7:

```python
import snap7

client = snap7.client.Client()
client.connect("127.0.0.1", 0, 1)  # rack=0, slot=1

# Read DB1.DBD2 (Real/Float, 4 bytes)
data = client.db_read(1, 2, 4)       # db_number=1, start=2, size=4
temperature = snap7.util.get_real(data, 0)
print(f"Temperature: {temperature} °C")
```

#### Full example: Omron FINS template

```json
{
  "name": "motor_speed",
  "address": "DM100",       // ← DM area address 100
  "data_type": "int16"
}
```

> 💡 **View addresses in the web UI**: Device Management → click "Data Points" → you can see each point's name, current value, timestamp and quality. Click "Edit" on a device to view and modify each point's protocol address, data type and generator parameters.
>
> 💡 **Custom addresses**: when creating a device you can freely specify each point's PLC address, so it exactly matches your real device's address table.

#### Modbus register types and function-code mapping

ProtoForge supports all four Modbus register areas, auto-detected from the address format:

| Register area | Address format examples | Modbus address range | Function codes | Notes |
| --------- | ----------- | -------------- | ------ | ---- |
| **Coil** | `0`, `00001`, `0x0`, `C0` | 00001–09999 | FC01 read / FC05 write single / FC0F write multiple | Bit operations, read/write |
| **Discrete Input** | `10001`, `1x0`, `DI0` | 10001–19999 | FC02 read | Bit operations, read-only |
| **Input Register** | `30001`, `3x0`, `IR0`, `I0` | 30001–39999 | FC04 read | Word operations, read-only |
| **Holding Register** | `0`, `40001`, `4x0`, `HR0`, `H0` | 40001–49999 | FC03 read / FC06 write single / FC10 write multiple | Word operations, read/write |

> 💡 **Auto-detection rule for plain numeric addresses**: `bool` type → Coil; any other type → Holding Register. If you want to use input registers or discrete inputs, use the 5-digit PLC address format (`30001`, `10001`, …) or the prefixed format (`IR0`, `DI0`, …).

#### Data types and register usage

Register usage and byte order per data type:

| Data type | Bytes | Registers used | Byte order | Protocols |
| -------- | ----- | ----------- | ------ | ------- |
| `bool` | 1 bit | 1 (bit) | — | Modbus (Coil/DI), S7 (DBX), FINS (CIO bit) |
| `int16` | 2 | 1 | Big-Endian | Modbus, S7 (DBW), FINS, MC |
| `uint16` | 2 | 1 | Big-Endian | Modbus, S7, MC |
| `int32` | 4 | 2 | Big-Endian | Modbus, S7 (DBD), MC |
| `uint32` | 4 | 2 | Big-Endian | Modbus, S7, MC |
| `float32` | 4 | 2 | Big-Endian (IEEE 754) | Modbus, S7 (DBD Real), FINS, MC |
| `float64` | 8 | 4 | Big-Endian (IEEE 754) | Modbus, S7 |
| `string` | variable | variable (2 bytes per register) | Big-Endian (UTF-8) | Modbus, S7 |
| `real` | 4 | 2 | Big-Endian | S7 only (same as float32) |

> ⚠️ **Byte order**: all ProtoForge protocols use **Big-Endian** uniformly — the byte order most industrial devices use. If your SCADA/HMI software is little-endian, you need to swap bytes on the acquisition side.
>
> For example: the `float32` value `1.0` is stored in ProtoForge as `0x3F800000`, split into two registers → `HR[n]=0x3F80, HR[n+1]=0x0000`. Read with pymodbus: `struct.unpack('>f', struct.pack('>HH', 0x3F80, 0x0000))` → `1.0`.

#### 📋 Tutorial: create a device from a real address table

Suppose your device manual contains this Modbus address table:

| Parameter | Modbus address | Data type | Unit | R/W |
| ------ | ----------- | -------- | ---- | ---- |
| Phase A voltage | 40001 | float32 | V | RO |
| Phase B voltage | 40003 | float32 | V | RO |
| Active power | 40005 | float32 | kW | RO |
| Power factor | 40007 | float32 | - | RO |
| Switch status | 00001 | bool | - | RW |

**Step 1: convert to the ProtoForge address format**

| Parameter | Manual address | ProtoForge address | data_type |
| ------ | --------- | ------------------ | --------- |
| Phase A voltage | 40001 | `0` (40001-40001=0) | float32 |
| Phase B voltage | 40003 | `2` (40003-40001=2) | float32 |
| Active power | 40005 | `4` | float32 |
| Power factor | 40007 | `6` | float32 |
| Switch status | 00001 | `00001` or `0` | bool |

> 💡 **5-digit PLC addresses are converted automatically**: you can also enter `40001`, `30001`, `10001`, `00001` directly, and ProtoForge subtracts the base address for you (40001 → offset 0, 30001 → offset 0).

**Step 2: create the device in the web UI**

1. Go to "Device Management" → click "Create Device"
2. Select the protocol `modbus_tcp` and enter a device name
3. In the point configuration, add each parameter from the table above, one by one
4. Set `slave_id` (e.g. `1`)
5. Save and start the device

**Step 3: verify with your own acquisition program**

```python
from pymodbus.client import ModbusTcpClient
import struct

client = ModbusTcpClient("127.0.0.1", port=5020)
client.connect()

# Read phase A voltage (address=0, float32, occupies 2 registers)
result = client.read_holding_registers(address=0, count=2, slave_id=1)
voltage_a = struct.unpack('>f', struct.pack('>HH', *result.registers))[0]

# Read phase B voltage (address=2)
result = client.read_holding_registers(address=2, count=2, slave_id=1)
voltage_b = struct.unpack('>f', struct.pack('>HH', *result.registers))[0]

# Read switch status (address=00001 → coil 0)
result = client.read_coils(address=0, count=1, slave_id=1)
switch_status = result.bits[0]

print(f"Phase A: {voltage_a}V, Phase B: {voltage_b}V, Switch: {'ON' if switch_status else 'OFF'}")
```

**It's that simple — ProtoForge's addresses are exactly the real device's addresses, so your acquisition code doesn't need to change a single line.**

#### Modbus RTU serial configuration

The Modbus RTU template supports full serial port parameter configuration:

```json
{
  "protocol": "modbus_rtu",
  "protocol_config": {
    "slave_id": 2,
    "serial_port": "COM3",
    "baudrate": 9600,
    "databits": 8,
    "parity": "even",
    "stopbits": 1
  }
}
```

| Parameter | Description | Options | Default |
| ---- | ---- | ------ | ------ |
| `serial_port` | Serial device path | Windows: `COM3`; Linux: `/dev/ttyUSB0` | — |
| `baudrate` | Baud rate | `1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200` | `9600` |
| `databits` | Data bits | `7, 8` | `8` |
| `parity` | Parity | `none, even, odd` | `even` |
| `stopbits` | Stop bits | `1, 1.5, 2` | `1` |

> 💡 **Works without serial hardware**: ProtoForge's Modbus RTU mode can also start with no physical serial port (using a virtual serial port or TCP-over-RTU bridging). On Linux you can create a virtual serial pair with `socat`: `socat -d -d PTY,raw,echo=0 PTY,raw,echo=0`.

#### Simulating multiple devices side by side

ProtoForge can simulate several devices at once on the **same protocol port**, just like multiple slaves hanging off one RS-485 bus:

**Multiple Modbus slaves on one port**:

```
Device A: slave_id=1, protocol=modbus_tcp, port=5020
Device B: slave_id=2, protocol=modbus_tcp, port=5020  ← same port, different slave_id
Device C: slave_id=3, protocol=modbus_tcp, port=5020
```

The acquisition program distinguishes devices by `slave_id`:

```python
# Read device A's data
result = client.read_holding_registers(address=0, count=2, slave_id=1)
# Read device B's data
result = client.read_holding_registers(address=0, count=2, slave_id=2)
```

> 💡 Each Modbus device can be given a different `slave_id` when created; they share the same protocol port but each keeps its own independent data space.

**Multiple devices for S7/OPC-UA/MQTT etc.**: every protocol supports creating multiple virtual devices on the same port, distinguished by device name / node namespace.

#### Write behavior

When your acquisition program writes data to ProtoForge, the behavior matches a real PLC exactly:

| Operation | ProtoForge response | Subsequent reads |
| ---- | --------------- | ----------- |
| **Write single coil (FC05)** | Normal response (echoes address + value) | Reading that address returns the written value |
| **Write multiple coils (FC0F)** | Normal response (echoes start address + quantity) | Reading that range returns the written values |
| **Write single register (FC06)** | Normal response (echoes address + value) | Reading that address returns the written value |
| **Write multiple registers (FC10)** | Normal response (echoes start address + quantity) | Reading that range returns the written values |
| **Read/Write multiple registers (FC17)** | Returns the read portion | The write takes effect at the same time |
| **Mask write register (FC16)** | Normal response | Register updated with AND/OR mask logic |

> ⚠️ **Writes vs. generators**: if a point has a `generator_type` (e.g. `random`, `sine`), the generator overwrites written values at every update cycle. To keep written values, set `generator_type` to `fixed`.

#### Data update frequency and generators

Each data point can be configured with a data generator to mimic how a real device changes over time:

| Generator | Description | Key parameters | Typical use |
| ---------- | ---- | -------- | ------- |
| `fixed` | Fixed value | `fixed_value` | Statuses, switches |
| `random` | Random value | `min_value`, `max_value` | Sensor noise simulation |
| `sine` | Sine wave | `min_value`, `max_value`, `period` | Periodically varying quantities |
| `increment` | Incrementing value | `min_value`, `max_value`, `step` | Flow meters, counters |
| `ramp` | Linear ramp | `start_value`, `end_value`, `duration` | Gradual process simulation |

```json
{
  "name": "temperature",
  "address": "0",
  "data_type": "float32",
  "generator_type": "sine",
  "min_value": 20.0,
  "max_value": 80.0,
  "period": 60,
  "update_frequency": 1.0
}
```

| Parameter | Description | Default |
| ---- | ---- | ------ |
| `update_frequency` | Data update frequency (seconds per update) | `1.0` (update once per second) |
| `period` | Sine period (seconds) | `60` |
| `step` | Increment step | `1.0` |
| `duration` | Ramp duration (seconds) | `10` |

> 💡 `update_frequency` controls how often the data changes. `0.5` means one update every 0.5 s (2 Hz); `5` means one update every 5 s — similar to a real device's sampling period.

### Method ②: EdgeLite auto-registration (the easy way)

If you use [EdgeLite](https://github.com/suoten/EdgeLiteGateway) as your gateway, ProtoForge can push device configurations to it automatically, skipping the manual device setup in EdgeLite. See the [EdgeLite gateway integration](../../README_zh-CN.md#-edgelite-网关对接) section below.

### Method ③: Manual configuration on standard gateways (Kepware / Node-RED / Ignition, etc.)

Taking Kepware as an example:

1. Start the Modbus TCP protocol service in ProtoForge (default port 5020)
2. Create a Modbus device in ProtoForge (note down the slave_id and the point addresses)
3. In Kepware, add a new Modbus TCP driver: set the IP to the machine running ProtoForge and the port to 5020
4. In Kepware, create a new device whose slave_id matches the one in ProtoForge
5. In Kepware, add tags whose addresses match the ones in ProtoForge

**It's that simple — to your gateway, ProtoForge is indistinguishable from a real PLC.**

> 💡 **The key mental model**: ProtoForge is not a gateway — it doesn't collect or forward data. It is the thing being polled — a virtual device. Your gateway / SCADA / acquisition program connects to it exactly as it would to a real device.
