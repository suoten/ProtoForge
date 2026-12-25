# ProtoForge Default Protocol Ports — All 39 Protocols

> Calibrated against `/api/v1/protocols` and the web UI (v1.22.11, re-verified on v1.23.x).
> 中文版：[完整上手教程 · 附录 14](../tutorials/ProtoForge完整上手教程.md)。
> Quick check for conflicts: run `protoforge doctor`, or click **Diagnose** on the protocol card in the web UI.

## Server / device-simulation protocols

| Protocol key | Display name | Default port | Notes |
| --- | --- | --- | --- |
| `modbus_tcp` | Modbus TCP | `5020` | Industry standard is 502 (privileged on Linux/Docker); ProtoForge defaults to 5020 to run without root |
| `modbus_rtu` | Modbus RTU | Windows `COM1` / Linux `/dev/ttyUSB0` | Serial, no TCP listener |
| `opcua` | OPC-UA | `4840` | |
| `opcua_client` | OPC-UA Client | `0` | Client/dial-out mode — no local listener |
| `s7` | Siemens S7 | `102` | Privileged port (<1024); needs root/admin rights or container capability |
| `fins` | Omron FINS | `9600` | |
| `mc` | Mitsubishi MC | `5000` | |
| `mqtt` | MQTT | `1883` | |
| `http` | HTTP RESTful | `18080` | Simulated REST API for the system under test — distinct from the admin UI on `8000` |
| `gb28181` | GB/T 28181 video | `5060` | SIP signaling |
| `bacnet` | BACnet/IP | `47808` | |
| `ab` | EtherNet/IP (CIP) | `44818` | |
| `fanuc` | FANUC FOCAS2 | `8193` | |
| `opcda` | OPC DA | `51340` | |
| `toledo` | Mettler-Toledo | `1701` | |
| `mtconnect` | MTConnect | `7878` | |
| `ethercat` | EtherCAT | `34980` | |
| `profinet` | PROFINET IO | `34964` | |
| `iec104` | IEC 60870-5-104 | `2404` | |
| `iec61850` | IEC 61850 | `1020` | Standard is 102 — moved to 1020 to avoid the S7 conflict (see `s7`) |
| `coap` | CoAP | `5683` | |
| `dds` | DDS | `7400` | |
| `dlt645` | DL/T 645 meter | `37120` | Chinese power-industry meter protocol |
| `cjt188` | CJ/T 188 meter | `37121` | |
| `mewtocol` | Panasonic MEWTOCOL | `2049` | |
| `custom_tcp` | Custom TCP | `38000` | |
| `custom_udp` | Custom UDP | `38001` | |
| `s7plus` | S7Comm-Plus | `10202` | |
| `dnp3` | DNP3 | `20000` | |
| `ads` | Beckhoff ADS | `48898` | |
| `sl651` | SL 651-2014 hydrology | `0` | Passive / no default listener |
| `dlt698` | DL/T 698.45 | `8899` | |
| `gdw1376` | Q/GDW 376.1 | `0` | Passive / no default listener |
| `sparkplug` | Sparkplug B | `0` | EoN dial-out — no local listener |

## Master / dial-out modes (connect to real devices)

| Protocol key | Display name | Local listener | Default target port |
| --- | --- | --- | --- |
| `modbus_master` | Modbus Master (TCP/RTU) | none | dials out to `502` |
| `s7_master` | S7 Master (client) | none | dials out to `102` |
| `iec104_master` | IEC 104 Master | none | dials out to `2404` |
| `dnp3_master` | DNP3 Master | none | dials out to `20000` |

## Notes

- **`default_port` vs `effective_port`**: as of v1.23.1 they agree. When a protocol is stopped and has no explicit user configuration, `effective_port` falls back to the registered default (e.g. `http`=18080, not a stale schema value). While running, `running_config.port` (the actually bound port) is the final authority.
- **Port conflicts**: run `protoforge doctor` to check occupied ports, missing dependencies and permission issues; or use the **Diagnose** button on each protocol card in the web UI.
- **Docker**: map the protocol ports you actually use, e.g. `-p 5020:5020 -p 4840:4840 -p 1883:1883 -p 18080:18080`. Mapping only `8000` leaves the web UI reachable but no protocol endpoint connectable.
- **Privileged ports**: `102` (S7) requires elevated rights. Prefer the elevated default, or change the port in the protocol's advanced configuration.
