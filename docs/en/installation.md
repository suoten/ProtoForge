> [← Back to README](../../README.md) · [完整中文文档 / Full Chinese docs](../../README_zh-CN.md)

## 📥 More Installation Methods

### Method 2: One-Click Script Deployment

✅ Windows · ✅ Linux · ✅ macOS

If you don't have Docker and don't want to type commands by hand, use the one-click script.

**Step 1: Download the project code**

Open <https://github.com/suoten/ProtoForge>, click the green **"Code"** button on the page → click **"Download ZIP"** → extract the downloaded ZIP file into a folder (e.g., the desktop).

> ⚠️ **The directory matters**: do not extract/install into system-protected directories such as `C:\Program Files`!
> Those locations are protected by system permissions, and dependency installation and data writes will fail there (typical error: `No module named 'pydantic'`).
> Extract into a **normal directory** instead (e.g., `D:\ProtoForge`, the desktop, or `C:\Users\your-username\Desktop` all work).

**Step 2: Run the installation script**

- **Windows**: open the extracted folder (usually named `ProtoForge-main`) and double-click `install.bat`
- **Linux / macOS**: open a terminal, change into the extracted folder (usually named `ProtoForge-main`), and run:
  ```bash
  chmod +x install.sh
  ./install.sh
  ```

The script automatically detects the Python version, creates a virtual environment, installs dependencies, and builds the frontend, then starts the service on its own.

**The installation window closes automatically** — the service runs in a separate window titled **"ProtoForge 服务运行中（请勿关闭）"** ("ProtoForge service running — do not close"). The log scrolling in real time is normal; closing that window = stopping the service. After a moment the browser opens **http://localhost:8000** automatically (the address shown in the script window); log in with `admin` / the password you set.

> 🌐 **http://localhost:8000 is the web UI**. The backend hosts the frontend automatically — no Nginx needed.

> 💡 If the script stalls while installing dependencies, it is almost always a network issue. Set up a China mirror first and retry:
>
> ```bash
> # pip mirror (pick either one; run in cmd or PowerShell)
> pip config set global.index-url https://mirrors.aliyun.com/pypi/simple/
>
> # npm mirror
> npm config set registry https://registry.npmmirror.com
> ```

### Method 3: Manual Deployment (Developers / Advanced Users)

✅ Windows · ✅ Linux · ✅ macOS

For users comfortable with the command line, or when you need custom configuration. See [DEPLOYMENT.md](../../DEPLOYMENT.md) for detailed steps.

### Desktop Edition: Just Double-Click to Run (New in v1.6.0)

A one-click option built for the scenario where "the on-site machine has no Docker and you don't want to install Python":

**Portable package (recommended)**: download `ProtoForge-v1.6.0-win64-portable.zip` (about 45MB) from [GitHub Releases](https://github.com/suoten/ProtoForge/releases) → extract → double-click `ProtoForge.exe` → the UI opens in the browser automatically. Data (devices/scenarios/templates) is stored in the `data\` directory next to the exe — **copy the whole folder to a USB drive or another machine and the configuration travels with it intact**.

> 📎 If the Release does not yet ship the zip asset, build it yourself (developer command below; requires Node.js + Python installed once).

```text
ProtoForge.exe                     ← Double-click: starts the service + opens the UI automatically (stays resident in the tray)
ProtoForge.exe doctor              ← Environment self-check
ProtoForge.exe install-service     ← Install as a Windows service (auto-start on boot)
```

Build the portable package yourself (developers):

```bash
python scripts/build_desktop.py    # PyInstaller build + produces dist/*.zip (acceptance gate: ≤300MB)
```

**Run desktop mode from source**: `python -m protoforge desktop` (default port 18080; automatically falls back to the next free port when occupied; launching it again simply opens the UI of the already-running instance). Optional tray support: `pip install 'protoforge-sim[desktop]'`.

<details>
<summary><b>📖 ⚙️ Auto-Start on Boot and Data Persistence on Windows (click to expand)</b></summary>

### Auto-Start on Boot and Data Persistence (Windows)

<details>
<summary><b>Run ProtoForge automatically on boot — click to expand</b></summary>

**Everyday startup**: just double-click `quickstart.bat` in the project folder (automatically checks the environment → starts the service → shows the access URL). As long as the window stays open, the service keeps running; close the window or press `Ctrl+C` to stop it.

**Option 1 (recommended, since v1.5.0): install as a Windows system service** — auto-start on boot, automatic restart after a crash, automatic log rotation. The two entry points are equivalent:

```text
protoforge install-service        ← Direct CLI install since v1.6.0 (administrator terminal)
scripts\install_service.bat       ← Repository script route
```

Requires [NSSM](https://nssm.cc/download) (place it at `tools\nssm.exe` or on the PATH). To uninstall:
`protoforge uninstall-service` or `scripts\uninstall_service.bat`.
Logs are written to `logs\service-out.log`. See the "Running as a Windows service" section of [DEPLOYMENT.md](../../DEPLOYMENT.md) for details.

**Option 2 (lightweight): auto-start via the Startup folder** — no administrator privileges required, ideal for personal PCs:

```text
scripts\install_autostart.bat   ← Double-click to install auto-start on boot in one step
```

- After installation, a hidden startup script is placed in your "Startup" folder and ProtoForge runs automatically after every boot and login
- **To uninstall auto-start**: press `Win + R`, type `shell:startup` and press Enter, then delete `ProtoForge_AutoStart.vbs` in the folder that opens
- Auto-start run logs are in `data\autostart.log` inside the project directory — check that file if startup fails

**Your data is never lost**: all configuration (devices, data points, scenarios, templates, rules) is stored in `data\protoforge.db` (a SQLite database) inside the project directory, regardless of whether the software is closed or the computer reboots. The next startup automatically restores all devices and their running state — no reconfiguration needed.

> ⚠️ Note: do not delete the `data` folder when upgrading versions; backing it up lets you migrate the entire configuration.

</details>

<details>
<summary><b>Windows — click to expand</b></summary>

```bash
git clone https://github.com/suoten/ProtoForge.git
cd ProtoForge
python -m venv venv
.\venv\Scripts\activate
pip install -e ".[all]"
cd web && npm install && npm run build && cd ..
protoforge demo
# Open http://localhost:8000 in the browser and log in with admin / admin (default password in demo mode; existing data is synced automatically)
# Override it with the PROTOFORGE_ADMIN_PASSWORD environment variable; in production mode (protoforge run) the password is generated randomly — see the startup banner
```

> ⚠️ If `.\venv\Scripts\activate` fails with "running scripts is disabled on this system", open PowerShell as administrator and run:
>
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```
>
> Then run activate again.

</details>

<details>
<summary><b>Linux / macOS — click to expand</b></summary>

```bash
git clone https://github.com/suoten/ProtoForge.git
cd ProtoForge
python3 -m venv venv
source venv/bin/activate
pip install -e ".[all]"
cd web && npm install && npm run build && cd ..
protoforge demo
# Or run in the background: protoforge demo -d
# Stop the background service: protoforge stop
# Open http://localhost:8000 in the browser and log in with admin / admin (default password in demo mode; existing data is synced automatically)
# Override it with the PROTOFORGE_ADMIN_PASSWORD environment variable; in production mode (protoforge run) the password is generated randomly — see the startup banner
```

</details>

<details>
<summary><b>Production environment (Nginx + domain + PostgreSQL) — click to expand</b></summary>

See [DEPLOYMENT.md](../../DEPLOYMENT.md) for details. The rough workflow:

1. Install system dependencies: `python3`, `nodejs`, `nginx`, `postgresql`
2. Clone the code + build the frontend + install backend dependencies
3. Configure the database connection and port in `.env`
4. Configure the Nginx reverse proxy
5. Manage the process with `systemd` or `supervisor`

</details>

***

#### 📋 Prerequisites at a Glance

| What to install   | Method 1 (Docker) | Method 2 (one-click script) | Method 3 (manual) |
| ----------------- | :---------------: | :-------------------------: | :---------------: |
| Docker Desktop    |     ✅ Required    |             ❌              |        ❌          |
| Python 3.10+      |        ❌          |         ✅ Required          |    ✅ Required     |
| Node.js 18+       |        ❌          |         ⚠️ Optional¹         |    ✅ Required     |
| Git               |        ❌          |         ✅ Required²         |    ✅ Required     |

> ¹ Without Node.js installed, the script automatically uses the pre-built frontend files shipped in the repository\
> ² The project code must be downloaded from GitHub (git clone, or download the ZIP from the web page)

**Download links for each tool**:

| Software           | Download link                                                 | Installation tips                                     |
| ------------------ | ------------------------------------------------------------- | ----------------------------------------------------- |
| **Docker Desktop** | [docker.com](https://www.docker.com/products/docker-desktop/) | Windows requires WSL2 enabled; install directly on macOS |
| **Python**         | [python.org](https://www.python.org/downloads/)               | On Windows, **be sure to check "Add Python to PATH"** during installation |
| **Node.js**        | [nodejs.org](https://nodejs.org/)                             | Download the LTS version (the green button on the left) |
| **Git**            | [git-scm.com](https://git-scm.com/downloads)                  | Just keep clicking Next                                |

***

#### 📦 Optional: Install More Protocols

`pip install -e .` installs only the core protocols (Modbus TCP/RTU, HTTP, GB28181, MC, FINS, AB, OPC-DA, FANUC, MTConnect, Toledo, PROFINET, EtherCAT, IEC 104, IEC 61850, CoAP, DDS, and Panasonic MEWTOCOL — 17 in total, ready out of the box). The following 4 protocols require extra dependencies:

```bash
pip install -e ".[all]"        # Install all 39 protocols
pip install -e ".[opcua]"     # OPC-UA
pip install -e ".[mqtt]"      # MQTT
pip install -e ".[bacnet]"    # BACnet
pip install -e ".[s7]"        # Siemens S7
```

| Protocol             | Extra install needed? | Default port | Description                                            |
| -------------------- | --------------------- | ------------ | ------------------------------------------------------ |
| Modbus TCP           | No                    | 5020         | Industrial standard communication protocol             |
| HTTP                 | No                    | 18080        | RESTful API simulation                                 |
| Modbus RTU           | No                    | Serial port  | Serial communication protocol                          |
| GB28181              | No                    | 5060         | Chinese national standard for video surveillance       |
| Mitsubishi MC        | No                    | 5000         | Mitsubishi PLC SLMP protocol                           |
| Omron FINS           | No                    | 9600         | Omron PLC FINS protocol                                |
| Rockwell AB          | No                    | 44818        | Rockwell EtherNet/IP                                   |
| OPC-DA               | No                    | 51340        | OPC Classic Data Access                                |
| FANUC FOCAS          | No                    | 8193         | FANUC CNC data acquisition                             |
| MTConnect            | No                    | 7878         | Machine-tool data interoperability standard            |
| Mettler-Toledo       | No                    | 1701         | Weighing instrument protocol                           |
| PROFINET IO          | No                    | 34964        | PI organization real-time industrial Ethernet protocol |
| EtherCAT             | No                    | 34980        | Beckhoff real-time industrial Ethernet protocol        |
| OPC-UA               | `[opcua]`             | 4840         | Unified Architecture protocol                          |
| OPC-UA Client        | `[opcua]`             | 4840         | OPC-UA client data acquisition                         |
| MQTT                 | `[mqtt]`              | 1883         | IoT messaging protocol                                 |
| BACnet               | `[bacnet]`            | 47808        | Building automation protocol                           |
| Siemens S7           | `[s7]`                | 102          | Siemens PLC protocol                                   |
| IEC 60870-5-104      | No                    | 2404         | Power telecontrol protocol (SCADA)                     |
| IEC 61850            | No                    | 102          | Substation automation standard (MMS)                   |
| CoAP                 | No                    | 5683         | Constrained IoT application protocol (UDP)             |
| DDS                  | No                    | 7400         | Data Distribution Service (pub/sub)                    |
| Panasonic MEWTOCOL   | No                    | 2049         | Panasonic FP-series PLC protocol                       |

***

</details>

## 🍓 ARM / Raspberry Pi Deployment

ProtoForge supports the ARM64 architecture and can run on Raspberry Pi, industrial gateways, and other low-power devices:

### Docker Deployment (Recommended)

```bash
# Raspberry Pi / ARM64 devices
docker run -d --name protoforge \
  -p 8000:8000 \
  -e PROTOFORGE_ADMIN_PASSWORD=admin \
  -v protoforge-data:/app/data \
  suoten/protoforge:latest
```

> The Docker image detects the CPU architecture automatically (amd64 / arm64) — no need to specify a platform.

### Python Source Deployment

```bash
# Install Python 3.10+
sudo apt install python3.10 python3.10-venv

# Clone and install
git clone https://github.com/suoten/ProtoForge.git
cd ProtoForge
python3.10 -m venv .venv
source .venv/bin/activate
pip install -e .

# Start
protoforge run --host 0.0.0.0 --port 8000
```

### Resource Consumption Reference

| Item                   | Minimum                 | Recommended               | Test baseline         |
| ---------------------- | ----------------------- | ------------------------- | --------------------- |
| **CPU**                | ARM Cortex-A53 (1.2GHz) | ARM Cortex-A72 (1.5GHz+)  | Raspberry Pi 4B (4GB) |
| **Memory**             | 256MB (10 devices)      | 512MB (50 devices)        | 1GB (100+ devices)    |
| **Disk**               | 100MB (app)             | 1GB (incl. data)          | —                     |
| **Concurrent devices** | 10                      | 50                        | 100+                  |
| **Protocol ports**     | 5 concurrently          | 10 concurrently           | all 39                |

> 💡 **Measured on a Raspberry Pi**: running 50 devices (Modbus + S7 + MQTT simultaneously) on a Raspberry Pi 4B (4GB), CPU usage is about 15% and memory about 180MB — completely smooth.

> ⚠️ **ARM limitations**: some protocol drivers (e.g., OPC-DA, FANUC FOCAS) depend on native Windows DLLs and are unavailable on ARM. The core protocols (Modbus, S7, OPC-UA, MQTT, FINS, MC, IEC 104, BACnet, CoAP, DDS) are fully supported on ARM64.
