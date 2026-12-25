# Troubleshooting

The most common issues, grouped by symptom. The full (Chinese) knowledge base
covers dozens more cases: [README_zh-CN.md 常见问题排查](../../README_zh-CN.md#-常见问题排查).

> 📌 Default ports for all 39 protocols: [protocol-ports.md](protocol-ports.md).

## Data & persistence

**Q: My devices disappeared after a restart.**

Persistence works (verified); the cause depends on deployment type:

| Deployment | Data location | Common cause of "loss" |
|---|---|---|
| Source / quickstart.bat | `<project>/data/protoforge.db` | another instance is running in a different directory (data is per-instance) |
| Portable exe | the `data\` folder **next to the exe** | ① running directly from inside the zip preview (data written to a temp dir); ② unzipping a new version to a different folder — **copy the old package's `data` folder into the same spot of the new package** to migrate |
| Docker | `/app/data` in the container | `docker run` without a volume — recreating the container wipes it. Use the official `docker-compose.simple.yml` (has the `protoforge-data` volume) or add `-v protoforge-data:/app/data` |

Backup: copy the single `protoforge.db` file. Also: don't run two instances
at once (e.g. source on 8000 + portable on 18080) — their data is completely
independent.

## Network connectivity

**Q: Devices on a VM subnet (e.g. 192.168.222.x) won't connect, but changing
the IP makes it work?**

A VM network-link issue. Three steps, from the client machine:

1. `ping <simulator-ip>` — fail = pure networking: check same subnet/mask on
   the virtual NIC and VM network mode (**host-only or bridged** — NAT blocks
   inbound connections).
2. `Test-NetConnection <simulator-ip> -Port <protocol-port>` — ping OK but
   port closed = **firewall** (VM subnets are usually classified as "Public",
   inbound blocked by default): allow inbound for ProtoForge's python.
3. Both OK but still dropping → enable `raw_frames` on the AB protocol's
   advanced config and check the version is ≥ v1.6.16 (AB servers used to
   kick idle connections after 30 s; now 300 s and configurable).

**Best trick**: when the HMI and ProtoForge are on the same machine, point
the master at `127.0.0.1` — loopback skips every NIC and firewall.

**Q: The portable exe binds 127.0.0.1:18080 — can LAN devices reach it?**

Yes. Since v1.6.19, add `PROTOFORGE_HOST=0.0.0.0` to the `.env` file **next
to the exe** and restart (or run `ProtoForge.exe desktop --host 0.0.0.0`).
Also make sure port 18080 is allowed through the firewall.

## Comms diagnosis

**Q: The HMI reports "communication error", but touching a value in the
simulator makes it recover?**

The link is fine (otherwise touching data wouldn't "recover") — this is the
HMI's **dead-value detection**: a value that never changes is reported as
suspicious after a timeout. Two fixes:

1. Change the point's generator from `fixed` to `random` with a small range
   (e.g. min=value−0.5, max=value+0.5) — closer to real sensor behaviour too;
2. or disable dead-value alarms on the HMI side.

**How to tell apart**: a real comms error makes the slave return an exception
code or timeout (the client reports Illegal Data Address etc.); dead-value
alarms happen while the link is perfectly healthy. The debugging direction is
completely different.

**Q: Does the Modbus RTU slave support RTU over TCP?**

Yes — three link modes, choose by what your client "speaks" (v1.16.2+):

| Client type | Link mode | Address |
|---|---|---|
| Modbus TCP/MBAP clients (Kepware/HMI TCP drivers) | `tcp_bridge` | TCP port 5021 by default |
| **RTU frames over TCP** (pymodbus `framer=RTU` over TCP, serial servers like NPort/USR-TCP232) | `rtu_over_tcp` (v1.16.2+) | TCP port 5022 by default |
| Real/virtual serial (com0com etc.) | `serial` | COM port |

Set it in the device's advanced config → Link Mode.

**Q: Modbus exception code cheat sheet?**

The response's function code = request + 0x80, followed by 1 exception byte:

- **02 Illegal Data Address** — address outside the slave's point table;
  nine times out of ten it's a notation mix-up (HMI's 40001 = holding
  register address 0)
- **01 Illegal Function** — the slave doesn't support that function code
- **03 Illegal Data Value** — write value out of range / wrong count / wrong
  type length
- **04 Slave Device Failure** — internal error on a real device
- **05/06** acknowledge/busy · **0A/0B** gateway unreachable / target not
  responding

Debug order: 02 → check the address notation; 01 → check the function code;
03 → check the value; only then look at the wire.

## Backend

**Q: `pip install -e .` fails with `externally-managed-environment`.**

No virtual environment is active. In the project directory:

```bash
python -m venv venv
# Windows: .\venv\Scripts\activate
# macOS/Linux: source venv/bin/activate
pip install -e .
```
