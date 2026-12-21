# ProtoForge — Products, Plans & Commercial Support

**The open-source edition of ProtoForge is free forever (MIT), including commercial use.**
Nothing that is already open is locked behind a paywall, and no protocol or device limit is ever imposed on the free edition.

Paid offerings come in two kinds:

- **Desktop Pro** — a *product* you can buy with a credit card in two minutes, built on top of the open core.
- **Support plans & services** — the author's engineering time: guaranteed response times, onboarding, rescue and custom development. Not software features.

📧 **Contact:** [suoten@163.com](mailto:suoten@163.com) · please use the subject line listed for each plan.

---

## Plans at a glance

| Plan | Price (USD) | Type | Best for |
|---|---|---|---|
| 🧩 **Desktop Pro** | **$99 / year** (self-serve, credit card) | Product | Field & commissioning engineers who need a MITM debugger and vendor presets on their laptop |
| 👥 **Team Pro** | **$590 / year** | Product + support | 3–20 person automation integrators and industrial software teams |
| 🚦 **Starter Support** | **$990 / year** | Support | A single engineer or small team running ProtoForge in test/CI |
| 🏭 **Business Support** | **$2,490 / year** | Support | Teams shipping SCADA/HMI/gateway products on a release schedule |
| 🏗️ **Team CI License** | **$4,800 / year** | Product + support | Test & R&D departments embedding the simulator in daily CI |
| 🎨 **Custom Development** | **from $150 / hour** | Service | Protocol adaptation, device templates, OEM pre-install, integration |
| 🔥 **48-Hour Rescue** | **$500 – $1,500 / case** | Service | A comms fault or deadline that cannot wait — start with the **free hex diagnosis** below |

**Desktop Pro** is bought self-serve with a credit card (checkout below). Support plans are invoiced in USD — **contract, PO and NDA are supported**; payment by bank transfer or international transfer provider, details issued with the invoice.

---

## 🧩 Desktop Pro — $99 / year (self-serve)

*Industrial Protocol MITM Debugger & Commissioning Kit — for the engineer on site, not just the lab.*

- **Transparent capture proxy** — sit between your HMI/SCADA and the real device (Modbus TCP today, more protocols in development), forward frames transparently and decode every frame field-by-field with timing annotations
- **Field-level message diagnosis console** — paste any frame hex and see it expanded Wireshark-style: offset (0-based vs 1-based) mistakes, float32 byte-order side-by-side, CRC/CS/BCC auto-check
- **Root-cause rule library** — known death patterns for common vendor integrations (KEPServerEX AB CIP, Inovance H5U, ThingsBoard telemetry presets)
- **Device configs in a fixed user directory** — upgrades never wipe your device/point-table setup
- **One-click commissioning report** — generate a written link-test report after each session, ready to attach to your acceptance paperwork
- **Pro support group + priority email** (48 h target)

Price: **$99 / year** (or **¥499 / 年** for customers in mainland China — [爱发电 · Desktop Pro](https://ifdian.net/a/protoforge)).

🛒 **Buy Desktop Pro ($99/year, secure checkout):** [Gumroad · ProtoForge Desktop Pro](https://suotenai.gumroad.com/l/protoforge-desktop-pro)

Delivery: license key by email within 1 business day of payment.

## 👥 Team Pro — $590 / year

For 3–20 person integrators and industrial software teams that need a shared commissioning environment — the tier between a single engineer and a full enterprise contract.

- **5 shared seats** on one team instance (web UI + desktop builds)
- **Any 1 industry plugin pack** included (packs are rolling out — power/698, automotive Open Protocol, water SL651/HJ212)
- **Pre-sales process demo scenarios** — pump stations, compressor stations, PV+storage microgrid scripts with physically-consistent data flows for customer demos
- **24-business-hour priority first response**
- Covers one organisation; invoiced annually, contract available

**Subject line:** `Team Pro`

## 🚦 Starter Support — $990 / year

- Email support with a **48-business-hour** first-response target
- Coverage for all protocol cores and the web UI
- Deployment help: Docker, bare metal, air-gapped networks
- Upgrade guidance when you move to a new release
- Covers **one organisation**, unlimited named engineers

**Subject line:** `Starter`

## 🏭 Business Support — $2,490 / year

Everything in Starter, plus:

- **24-business-hour** priority first response
- One **2-hour guided onboarding session** — screen sharing plus written chat, no voice or video call needed; recording on request
- Covers the **entire ProtoForge platform** under a single agreement — all protocol cores, the web UI and the Desktop edition
- Upgrade compatibility assurance: we test your scenario against new releases before you roll them out
- Direct line to the maintainer for release-blocking issues

**Subject line:** `Business`

## 🏗️ Team CI License — $4,800 / year

For test and R&D departments that run the simulator as part of a pipeline:

- Embed the simulator in your **CI/CD pipeline** or a shared team point-table instance
- Multi-instance concurrency and unlimited test runs
- Deployment support and pipeline integration guidance included
- Covers one organisation, unlimited named engineers

**Subject line:** `Team CI`

## 🎨 Custom Development — from $150 / hour

Quoted per project after a short written scope. Typical work:

- **Protocol adaptation** — vendor dialects, undocumented frames, cold protocols
- **Device templates** — build a template for a device your team actually owns
- **OEM pre-installation** — ship ProtoForge inside your product image
- **CI/CD and test-automation integration**
- **Conformance pre-test consulting** before certification

Minimum engagement: 4 hours. Fixed-price quotes are available once the scope is agreed in writing.

**Subject line:** `Custom dev`

## 🔥 48-Hour Rescue — $500 – $1,500 / case

For deadline emergencies: a line that will not come up, a gateway that misbehaves under load, a certification next week.

**Not sure what's wrong yet? Start free.** Paste a few frames of your faulting hex traffic into the frame diagnosis console — built into **Desktop Pro**, and also available for a free first check on the official demo site ([protoforge.jjtt.net](https://protoforge.jjtt.net)) — you get the fields decoded and the most likely root causes in seconds, no signup. If it does not locate the fault, send the full capture and the rescue below takes over.

- Capture-based fault localisation (pcap / Wireshark / built-in capture proxy)
- Written findings within 48 hours of receiving the capture and the description
- Work continues until the fault is located or the scope is formally closed
- Priced by scope: **$500** for a single-protocol diagnosis, **$1,500** for multi-protocol or vendor-dialect work
- Solves or refunds — and yes, an invoice/contract is available on request

**Subject line:** `Rescue`

---

## 🎁 Launch offer

The first **three Business Support** customers get **50% off year one** in exchange for one anonymised case study (no company name, no customer data).

---

## Frequently asked

**Does a paid plan unlock extra features?**
The MIT edition is complete for simulation and testing — that stays free forever. Desktop Pro and the industry plugin packs are *additional products* built on the open core (capture proxy, diagnosis console, vendor packs); support plans buy response-time guarantees, onboarding and engineering hours.

**Can I get an invoice, contract or PO?**
Yes for all plans. Desktop Pro receipts are issued automatically at checkout; support plans and services: send the company details and the plan name, a contract and invoice in USD are issued before payment.

**Do you sign an NDA?**
Yes, a mutual NDA before any technical discussion.

**Is the source code auditable?**
Yes — [github.com/suoten/ProtoForge](https://github.com/suoten/ProtoForge), MIT licensed.

**Are voice or video calls required?**
No. Support, onboarding and reviews are handled in writing and by screen sharing. No voice or video call is required at any point in the engagement.

**What is not covered?**
Third-party products (PLCs, gateways, SCADA platforms) that are not part of ProtoForge, and on-site travel. Remote work only.

---

## ⚠️ Official channel notice

The only official ProtoForge repository is [github.com/suoten/ProtoForge](https://github.com/suoten/ProtoForge), the mirror is [gitee.com/suoten/ProtoForge](https://gitee.com/suoten/ProtoForge), and the official image is [suoten/protoforge](https://hub.docker.com/r/suoten/protoforge).

ProtoForge's open-source edition is free forever. **Anyone charging a "ProtoForge software licence fee" — other than the official Desktop Pro / Team Pro editions and services listed on this page — is not affiliated with this project.**
