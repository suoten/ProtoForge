# ProtoForge UX 改进清单（内部，请勿对外发布）

> 来源：获客手册 05 篇《8 条低成本软件改进建议》。**全部已于 v1.22.9 实现。**

## P0（已完成 · v1.22.9）

1. **设备页协议服务未启动强提醒 + 一键启动** ✅
   - Devices.vue：全部未启动 → 原有提醒条升级为就地「立即启动」按钮；
   - 部分未启动 → 新增提醒条，列出**设备实际用到但未启动的协议**（names），就地一键启动（startNeededProtocols）。
2. **设备连接卡片（小白免口算）** ✅
   - 设备测点弹窗顶部新增连接卡片：`连接地址: 127.0.0.1:5020`（协议实际生效端口）+ `从站号` + 一键复制 + 「查看连接指南」入口；
   - 偏移提示：地址列本就是 `0 (40001)` 格式，卡片下方加一行说明（0 起始 / 括号内 1 起始）。
3. **word_order 下拉文案人话化** ✅
   - 前端 fieldOptionsWithLabels：`big → ABCD 大端（默认 · 多数标准客户端）`、`little → CDAB 小端序（Kepware / 部分国产组态推荐）`，键值不变（向后兼容存量配置）；
   - word_order/slave_id/rack/slot 字段描述改用当前语言（zh/en i18n），不再显示后端英文长描述。
4. **首次登录 3 步引导** ✅（原已有引导卡，本次增强）
   - Dashboard 设备数==0 时的引导卡新增「一键启动全部协议」按钮——第 1 步可就地完成。

## P1（已完成 · v1.22.9）

5. **PROTOFORGE_SEED_DEMO=1 开箱演示包** ✅
   - cli.py：非 demo 启动时设置该环境变量 → 复用 demo 数据种子（演示设备 + 场景 + 自动拉起协议服务）。
6. **protoforge doctor 体检增强** ✅
   - 新增 `check_path_issues`：非 ASCII 安装路径警告、微软商店占位 Python 报错；
   - 新增 `check_runtime_health`：服务可达时经 /health 汇报协议启停（"设备已建但协议未启动"提醒）、容器环境端口映射提示；
   - `check_http_port` 智能区分「服务已在运行」与「端口真被占用」；
   - 发现的真实问题（待修，记入 backlog）：**iec61850 与 s7 默认共用端口 102**——需给 iec61850 换默认端口。
7. **Docker 端口映射自检提示** ✅
   - /health 返回 `in_container`（main.py `_in_container_hint()`）；
   - 协议服务页顶部安静提示条（protocols.dockerPortHint）。

## P2（已完成 · v1.22.9）

8. **关键输入框 `?` 悬浮解释** ✅（以字段描述文案落地）
   - Register Word Order / Slave ID / Rack / Slot 四个字段在创建、高级创建、编辑设备三处弹窗均显示当前语言的 1 句话解释（复用第 4 篇术语词典内容）。
