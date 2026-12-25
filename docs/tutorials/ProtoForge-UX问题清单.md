# ProtoForge 新手体验（UX）问题清单 — v1.22.11 实测

> 记录版本：**v1.22.11**（提交 `21f37d3`）  
> 记录时间：2026-12-24 ~ 2026-12-25  
> **✅ 全部 8 项已于 v1.23.1 修复**（回归测试见 tests/test_ux_checklist_fixes.py），下表状态列已同步更新。
> 测试环境：Windows + Python 源码运行，临时实例 `http://127.0.0.1:8124`，临时数据库 `E:\Personal\Temp\opencode\pf-guide2.db`，管理员 `admin/admin`  
> 关联教程：[ProtoForge 完整上手指南](ProtoForge完整上手教程.md)

## 说明

本清单只记录**在 v1.22.11 上真实复现或经代码确认仍存在**的问题；v1.22.9 / v1.22.10 已修复的历史问题单独列在文末，不再计入待办。

优先级定义：

| 优先级 | 含义 |
| --- | --- |
| **P0** | 阻断使用、数据丢失或安全问题 |
| **P1** | 核心流程给出错误结果或严重误导 |
| **P2** | 明显影响新手上手，或某功能对普通用户不可用 |
| **P3** | 文案、翻译、一致性等体验瑕疵，不阻断主流程 |

---

## 问题总览

| 编号 | 优先级 | 问题 | 涉及页面 / 接口 | 当前状态 |
| --- | --- | --- | --- | --- |
| UX-01 | **P1** | “一键测试全部”把未启动的协议也报成 passed，造成 100% 通过的假象 | `/testing`、`POST /api/v1/tests/quick-test`、`GET /api/v1/tests/suggestions` | ✅ 已修复 (v1.23.1) |
| UX-02 | **P2** | 批量启动协议耗时长、弹窗不可取消/关闭，失败原因不可见 | `/protocols`、协议启动接口 | ✅ 已修复 (v1.23.1) |
| UX-03 | **P2** | 模板市场“提交模板”按钮与弹窗整段显示原始 i18n 键名 | `/marketplace` | ✅ 已修复 (v1.23.1) |
| UX-04 | **P2** | 官方 README / 指南仍写 138+ 模板、HTTP REST 8080、旧按钮名与旧 CLI 参数 | README_zh-CN、README、docs/guides、docs/en | ✅ 已修复 (v1.23.1) |
| UX-05 | **P3** | 场景导入校验提示中英混杂，直接暴露英文 JS 报错 | `/scenarios` | ✅ 已修复 (v1.23.1) |
| UX-06 | **P3** | 单协议启动确认框 / 进度弹窗显示内部协议标识而不是显示名 | `/protocols` | ✅ 已修复 (v1.23.1) |
| UX-07 | **P3** | 协议列表 `effective_port` 与 `default_port` 在未启动状态下不一致 | `GET /api/v1/protocols` | ✅ 已修复 (v1.23.1) |
| UX-08 | **P3** | 快速测试确认框文案把按钮名当测试对象：“将对 一键测试全部 执行测试” | `/testing` | ✅ 已修复 (v1.23.1) |

---

## UX-01（P1）：“一键测试全部”把未启动协议也报成 passed，产生 100% 通过的误导结果

### 复现步骤

1. 启动 ProtoForge v1.22.11，只启动 3 个左右的协议（例如 `modbus_tcp`、`http`、`s7plus`），保持其余协议停止。
2. 打开 `/testing`（仿真测试）。
3. 页面“可选”建议显示：**“测试 3 个运行中的协议 — 验证所有运行中协议的连通性”**。
4. 点击右上角 **一键测试全部**，在确认框中点击 **执行测试**。
5. 等待测试完成，查看结果卡片。

### 实际现象

- 测试报告显示：**通过率 100%**，**总数 43 / 通过 43 / 失败 0 / 错误 0**。
- 展开可见 43 个用例 = 3 个设备测试 + 1 个场景测试 + **39 个协议测试**。
- 39 个协议测试全部显示 `passed`，包括当时明显处于停止状态的 `modbus_rtu`、`opcua`、`s7`、`mqtt` 等。
- 点击建议里的 **立即测试（测试 3 个运行中的协议）** 走的是 `scope=protocol`，同样会遍历全部协议，而不只是运行中的协议。

### 证据 / 代码位置

- 前端点击“一键测试全部”调用 `POST /api/v1/tests/quick-test?scope=all`；协议建议卡片调用 `scope=protocol`。
- `protoforge/api/v1/test_routes.py` 的 `quick_test()`：
  - `scope == "all"` 会先处理全部设备、全部场景，再进入 `if scope == "all" or scope == "protocol"`；
  - 该分支遍历 `engine.get_all_protocol_servers()` 的**全部协议**，而不是 `status == running` 的协议；
  - 协议未运行时，仅追加一步 `GET /health`，断言 HTTP 200 即通过（代码注释写明“协议未运行”时用 health 检查兜底），所以停止的协议也会得到 `passed`。
- `GET /api/v1/tests/suggestions` 生成建议时只统计运行中协议，但 `scope=protocol` 执行时未按运行状态过滤，**建议描述与执行范围不一致**。
- 实测报告：3 个设备 + 1 个场景 + 39 协议 = 43；3 个协议运行中，但 39 个协议用例全部 passed。

### 影响

- 新手或测试人员看到 **100% 通过**，会误以为所有协议端口都已监听并可连接，实际 36 个协议根本没启动。
- 接入 CI 后会产生**假绿（false green）**，掩盖协议未启动、端口未监听等真实问题。
- “测试 N 个运行中的协议”与实际执行的测试范围不符，降低测试功能可信度。

### 期望体验

- `scope=protocol` 只测试当前**运行中**的协议；未启动协议不生成 `passed` 用例。
- `scope=all` 若确实要覆盖全部协议，未启动协议应明确标记为 **skipped / 未测试 / 未启动**，不能计入通过率，也不应以 `/health` 200 冒充“协议测试通过”。
- 或把“协议配置检查”和“协议端口连通性测试”拆成两个不同用例 / 不同名称，避免歧义。
- 设备在协议未启动时是否 pass 也应显式标注“仿真数据，未验证端口”，不要与真实连通性通过混在一起。

### 涉及页面 / 接口 / 源码

- 页面：`/testing`（仿真测试）
- 接口：`POST /api/v1/tests/quick-test?scope=all|protocol`、`GET /api/v1/tests/suggestions`
- 源码：`protoforge/api/v1/test_routes.py`（`quick_test`、`get_test_suggestions`）
- 前端：`web/src/views/Testing.vue`

---

## UX-02（P2）：批量启动协议耗时长、进度弹窗不可取消，失败原因不可见

### 复现步骤

1. 协议服务页 `/protocols` 有大量协议处于“已停止”状态（初始通常 38 个左右）。
2. 点击页面顶部 **全部启动**（或批量启动入口）。
3. 确认框提示“将启动 N 个已停止的协议，可能占用大量端口和资源。确定继续？”后点击 **启动**。
4. 观察“批量启动协议”进度弹窗。

### 实际现象

- 批量启动逐项串行执行，进度显示“正在启动 x/N...”，每一项切换大约要 2 秒以上；实测单协议启动约 2~2.5 秒，按代码每项之间还额外 `await delay(200)`。36 个左右协议估算需要 **80 秒以上**。
- 进度弹窗设置 `:mask-closable="false"`、`:close-on-esc="false"`，未完成时底部按钮是**禁用的“启动中...”**，没有取消按钮，也不能最小化或关闭。
- 失败协议在列表中只显示红色 **失败** 标签，不显示失败原因（端口冲突、依赖缺失等）；完成后也只有“成功 X 个，Y 个失败”的汇总提示。
- 用户若想中途停止只能刷新或关闭浏览器标签页，操作无法取消，后台启动流程仍可能继续。

### 证据 / 代码位置

- `web/src/views/Protocols.vue`：
  - `doStartAll()` 用 `for` 循环 `await api.startProtocol(p.name, null)` 串行启动；
  - 每项后 `if (i < stopped.length - 1) await delay(200)`；
  - `catch` 只设置 `batchItems.value[i].status = 'error'` 与 `failCount++`，没有保存 `e.response?.data?.detail` 展示；
  - 进度弹窗 `:mask-closable="false" :close-on-esc="false"`，`progressDone` 为 false 时只渲染禁用的“启动中...”按钮。
- `protoforge/engine/engine.py` 的 `start_protocol()` 启动后会循环等待最多 10 次 × 0.2s（约 2 秒）观察状态，所以每个协议至少约 2 秒。

### 影响

- 新手容易一上来点“全部启动”，随后被锁在弹窗里等待 1 分钟以上，误以为页面卡死。
- 启动多个协议会占用大量端口，同时弹出的失败无法定位具体原因。
- 无法取消意味着误点后只能等待或强关页面。

### 期望体验

- 进度弹窗提供 **取消 / 后台运行 / 关闭** 入口；批量启动支持中断，已启动的协议保留。
- 将批量启动改为有限并发（例如 3~5 并发）或提供“快速启动常用协议”分组，显著缩短等待时间。
- 每个失败项展示具体失败原因（可展开/悬停），并在结束时提供“重试失败项”。
- 或在点击“全部启动”前提示预计耗时和协议数量，引导新手优先单个启动。

### 涉及页面 / 接口 / 源码

- 页面：`/protocols`
- 接口：`POST /api/v1/protocols/{name}/start`、`POST /api/v1/protocols/start-all`
- 源码：`web/src/views/Protocols.vue`（`startAll` / `doStartAll` / 进度弹窗）、`protoforge/engine/engine.py`（`start_protocol`）

---

## UX-03（P2）：模板市场“提交模板”按钮与弹窗显示原始 i18n 键名

### 复现步骤

1. 打开 `/marketplace`（模板市场）。
2. 观察顶部右侧“提交模板”按钮。
3. 点击该按钮，观察弹窗标题和内容。

### 实际现象

- 按钮文字显示为 `?? marketplace.contribute`（emoji 未正常显示或显示为 `?`，后面是原始键名 `marketplace.contribute`）。
- 点击后弹窗内直接显示：
  - `marketplace.contributeTitle`
  - `marketplace.contributeDesc`
  - `marketplace.contributePlaceholder`（作为输入框占位）
  - `marketplace.contributeSubmitter`
  - `marketplace.contributeNote`
  - `marketplace.contributeSubmit`
- 同一页面的其余内容（标题、分类、一键创建设备等）是正常中文。

### 证据 / 代码位置

- `web/src/views/Marketplace.vue` 使用了 `t('marketplace.contribute')`、`t('marketplace.contributeTitle')`、`t('marketplace.contributeDesc')`、`t('marketplace.contributePlaceholder')`、`t('marketplace.contributeSubmitter')`、`t('marketplace.contributeNote')`、`t('marketplace.contributeSubmit')`。
- `web/src/i18n.js` 的 `marketplace` 文案块（中文与英文）缺少上述键；`contribute` 相关键位于其他命名空间（模板页），没有在 `marketplace` 下定义。
- 用脚本扫描 19 个主要页面，只有 `/marketplace` 页面文本里出现了未翻译的 `xxx.yyy` 键名。

### 影响

- 模板贡献功能对中文用户完全不可用：用户看不懂标题、说明和占位提示，不知道该粘贴什么格式。
- 在主要功能页出现原始 i18n 键名，明显影响产品完成度观感。

### 期望体验

- 在 `i18n.js` 的 `marketplace` 块补齐 `contribute`、`contributeTitle`、`contributeDesc`、`contributePlaceholder`、`contributeSubmitter`、`contributeNote`、`contributeSubmit` 等中英文文案，或复用模板页的同一组键并移除缺失键引用。
- 按钮图标使用正常可显示的 emoji / SVG，避免出现 `??`。

### 涉及页面 / 接口 / 源码

- 页面：`/marketplace`
- 源码：`web/src/views/Marketplace.vue`、`web/src/i18n.js`

---

## UX-04（P2）：官方文档与当前版本不一致（端口、模板数、按钮名、CLI 参数）

### 复现步骤 / 对比方式

按 v1.22.11 实测界面与控制台输出，对照仓库 README 与指南阅读。

### 实际现象

| 文档写法 | v1.22.11 实际 |
| --- | --- |
| README_zh-CN / README 多处写 **138+ 设备模板**；`docs/guides/01`、`docs/guides/02` 也写 138+ | 界面 `/templates` 与 `/marketplace` 均显示 **140 个模板**；`/api/v1/templates` 返回 140 条 |
| README_zh-CN 协议端口表、`docs/guides/03` 写 **HTTP REST 8080** | 实际默认 **18080**；`/protocols` 卡片与启动后监听端口均为 18080 |
| `docs/guides/02` 写 **仿真测试 → 点击「测试全部」** | 实际按钮为 **一键测试全部**，另有 **立即测试** |
| README_zh-CN 说测试计划 CLI 用 `--plan-id` 指定计划 | 实际 `protoforge test run` 参数为 `--plan`，且 `--format junit/json/html` |
| `docs/guides/01` 说“启动「协议服务」→ 点击右上角「全部启动」”；部分旧段落未说明批量启动耗时 | 当前界面顶部按钮是“全部启动”，但会串行启动几十个协议且不可取消，新手直接照做体验差（见 UX-02） |

### 证据 / 位置

- `README_zh-CN.md`：第 7、36、55、171、228、238、473、1021、1125、1799、1905、2003 等处写 138+ 或 HTTP 8080；CLI 段落使用旧参数名。
- `README.md`：第 7、45、94 行写 138+ device templates。
- `docs/guides/01-protoforge-first-10-minutes.md`：第 68、95 行写 138+；`docs/guides/02-protoforge-devices-rules-guide.md`：第 79–80 行写“测试全部”。
- `docs/guides/03-protoforge-connection-troubleshooting.md`：端口表写 HTTP REST 8080。
- `docs/en/troubleshooting.md` 等英文文档也写 8080。
- 实测：`GET /api/v1/protocols` 返回 `http.default_port=18080`；启动后 `running_config.port=18080`，本机 `Get-NetTCPConnection` 确认监听 18080。

### 影响

- 新手照 README 把 HTTP 客户端连到 8080，发现连不上，需要额外排错。
- 文档写 138+、旧按钮名，会让人以为界面和自己看到的不是同一个版本，降低信任。
- CI 按旧 `--plan-id` 参数执行会直接报错。

### 期望体验

- 统一更新 README / README_zh-CN / docs/guides / docs/en 中的模板数（140）、HTTP 默认端口（18080）、测试按钮名称和 CLI 参数。
- 对数字类信息尽量改为由脚本校验或在发布前跑一致性检查，避免版本迭代后再次过期。
- 旧教程（包括未跟踪草稿）如不在本次维护范围，可在文首标注“以当前版本为准”或归档。

### 涉及页面 / 文档

- 页面：`/templates`、`/marketplace`、`/protocols`、`/testing`
- 文件：`README_zh-CN.md`、`README.md`、`docs/guides/01-*`、`docs/guides/02-*`、`docs/guides/03-*`、`docs/en/*`

---

## UX-05（P3）：场景导入校验提示中英混杂，直接暴露英文 JS 报错

### 复现步骤

1. 打开 `/scenarios`，点击 **导入场景**。
2. 在 JSON 文本框中输入：
   - 空内容并点击“导入”：提示中文“请输入场景 JSON”。
   - 输入 `123` 并点击“导入”。
   - 输入 `{"name":"x"}`（缺少 `id`）并点击“导入”。
   - 输入非法 JSON，例如 `{bad}` 并点击“导入”。

### 实际现象

- 非对象输入提示：`JSON 格式错误: expected object`
- 缺少必填字段提示：`JSON 格式错误: missing required fields (id, name)`
- 非法 JSON 时，直接把浏览器 `SyntaxError` 的英文细节拼在中文前缀后，例如 `JSON 格式错误: Expected property name or '}' in JSON at position 1`。
- 导入弹窗中的格式说明本身是中文，但错误输出混入英文技术片段。

### 证据 / 代码位置

- `web/src/views/Scenarios.vue`（`importScenario`）：
  - `message.error(t('scenarios.jsonFormatError') + ': expected object')`
  - `message.error(t('scenarios.jsonFormatError') + ': missing required fields (id, name)')`
  - `message.error(t('scenarios.jsonFormatError') + ': ' + e.message)`
- 后端部分场景相关校验错误也仍是英文（例如 `Scenario ID is required`、`Scenario name is required`），出现在 `protoforge/api/v1/scenario_routes.py`。

### 影响

- 中文新手可能看不懂英文错误，尤其 `SyntaxError` 原始信息较长、术语多，不知道应该改哪里。
- 与本产品其他中文提示风格不一致。

### 期望体验

- 改为完整中文提示，例如：
  - “JSON 格式错误：顶层必须是一个对象（需包含 id 和 name）”
  - “缺少必填字段：id、name”
  - “JSON 语法错误：请检查第 X 行 / 括号、引号是否配对”（可保留原始错误在可展开详情中）
- 后端返回的场景校验错误也同步做中文映射或前端兜底翻译。

### 涉及页面 / 接口 / 源码

- 页面：`/scenarios`
- 接口：`POST /api/v1/scenarios/import`、`POST /api/v1/scenarios`
- 源码：`web/src/views/Scenarios.vue`、`protoforge/api/v1/scenario_routes.py`

---

## UX-06（P3）：单协议启动确认框 / 进度弹窗显示内部协议标识而非显示名

### 复现步骤

1. 打开 `/protocols`。
2. 在 OPC-UA 卡片（或任意协议卡）点击 **一键启动**。
3. 查看确认框文案；点击“启动”后查看进度弹窗标题和步骤文案。

### 实际现象

- 确认框内容：`启动协议 "opcua" 将开放网络端口并消耗系统资源，确定继续？`
- 进度弹窗：`正在启动协议 / 正在启动 opcua...`
- 卡片上显示的协议名是 `OPC-UA`，用户看到内部标识 `opcua` 会感到突兀，不知道两者是否同一个东西。
- 单协议停机的确认框同样使用内部标识（代码中 `confirmStopDesc`、`stoppingProtocol` 也用 `name`）。

### 证据 / 代码位置

- `web/src/views/Protocols.vue`：`quickStart(name)` 中 `content: t('protocols.confirmStartDesc', { name })`，直接传内部 key `name`；`doStartProtocol` 中 `progressTarget.value = name`，模板显示 `t('protocols.startingProtocol', { name: progressTarget })`。
- 同一页的批量进度列表已经使用 `p.display_name || p.name`，单协议流程没有复用显示名。

### 影响

- 文案不统一；对不熟悉协议内部 key 的用户造成轻微困惑。
- 与批量启动弹窗中显示“OPC-UA”不一致。

### 期望体验

- `quickStart` / `doStartProtocol` / 停止流程传入 `display_name || name` 展示，例如“启动协议 "OPC-UA"...”“正在启动 OPC-UA...”。
- 日志和 API 仍保留内部协议标识即可。

### 涉及页面 / 源码

- 页面：`/protocols`
- 源码：`web/src/views/Protocols.vue`

---

## UX-07（P3）：协议列表 `effective_port` 与 `default_port` 在未启动时不一致

### 复现步骤

1. 保持 `http` 和 `s7plus` 协议处于停止状态（或重启后在未启动时直接查询）。
2. 登录后请求 `GET /api/v1/protocols`。
3. 对比 `http` 与 `s7plus` 的 `default_port`、`effective_port`、`running_config.port`。
4. 再通过界面或**不带请求体的** `POST /api/v1/protocols/http/start`、`/s7plus/start` 启动，再次查询并检查实际监听端口。

### 实际现象

- 未启动时：
  - `http`：`default_port=18080`，但 `effective_port=8080`
  - `s7plus`：`default_port=10202`，但 `effective_port=102`
- 正常通过界面启动（或 POST 不带 body，使用默认配置）后：
  - `http` 实际监听 `18080`，`effective_port` 变为 `18080`，`running_config.port=18080`
  - `s7plus` 实际监听 `10202`，`effective_port` 变为 `10202`，`running_config.port=10202`
- 也就是说，未启动时 `effective_port` 来自协议服务器 schema 的旧默认值（8080 / 102），而不是当前配置的默认端口。

### 证据 / 代码位置

- `protoforge/engine/engine.py` 的 `get_protocols()`：
  - 先读取 `server.get_config_schema()` 中的默认值作为 `effective` 打底；
  - 再叠加 `_last_protocol_configs` 和 `actual_port`；
  - 协议未启动且从未保存过显式配置时，`effective` 保留 schema 旧默认值（`protoforge/protocols/http/server.py` 的 schema default 为 8080；`protoforge/protocols/s7plus/server.py` 的 schema default 为 102）。
  - `default_port` 则来自 `get_protocol_port_map()`，为 18080 / 10202。
- 实测 API 返回与 `Get-NetTCPConnection` 监听端口变化见上。

### 影响

- Web 卡片使用 `default_port` 展示且正常启动使用配置默认值，因此普通界面用户基本不受影响。
- 但外部脚本、MCP 工具或第三方集成若在启动前读取 `effective_port` 作为“将要监听的端口”，会读到 8080 / 102，可能连接失败或误判冲突。
- 也可能让用户误以为 S7Comm-Plus 会与 S7 的 102 冲突。

### 期望体验

- 协议未启动且没有显式覆盖配置时，`effective_port` 应回退为当前配置默认端口（`port_map[name].port`），即 `http=18080`、`s7plus=10202`。
- 或者清理协议服务器 schema 中过期的 `port` 默认值，使其与 `config.py` 默认端口一致。

### 涉及页面 / 接口

- 接口：`GET /api/v1/protocols`
- 源码：`protoforge/engine/engine.py`、`protoforge/protocols/http/server.py`、`protoforge/engine/defaults.py`

---

## UX-08（P3）：快速测试确认框把按钮名当测试对象

### 复现步骤

1. 打开 `/testing`。
2. 点击右上角 **一键测试全部**。
3. 查看确认弹窗文案。

### 实际现象

弹窗显示：

> 确认执行快速测试  
> 将对 **一键测试全部** 执行测试，可能会写入测试数据。确定继续？

按钮名被当成 `scope` 显示，读起来像“对‘一键测试全部’执行测试”，语义不通。点击具体建议的“立即测试”时可能显示“将对 protocol 执行测试”之类的内部 scope 或对象名。

### 证据 / 代码位置

- `web/src/views/Testing.vue` 的 `runQuickTest(scope, targetId)` 使用 `confirmQuickTestDesc: '将对 {scope} 执行测试，可能会写入测试数据。确定继续？'`，传入的是 scope / 按钮标签。
- 实测弹窗文本为“将对 一键测试全部 执行测试，可能会写入测试数据。确定继续？”。

### 影响

- 文案不通顺，用户不清楚到底要测试哪些内容（设备、场景还是协议）。
- 属于小文案问题，但出现在核心测试入口的确认弹窗中。

### 期望体验

- 改为面向对象的描述，例如：
  - 一键测试全部：“将执行快速测试（包含设备读写、场景与协议检查），过程中可能写入测试数据。确定继续？”
  - 单条建议：“将对设备 guide-meter 执行测试，过程中可能写入测试数据。确定继续？”
- 内部 scope 值不要直接展示给用户。

### 涉及页面 / 源码

- 页面：`/testing`
- 源码：`web/src/views/Testing.vue`、`web/src/i18n.js`（`testing.confirmQuickTestDesc`）

---

## 已在 v1.22.9 / v1.22.10 修复，本版本不再复现的项

以下问题在旧版测试中出现过，v1.22.11 实测已修复或已改善，记录在此避免重复报：

| 历史问题 | 当前 v1.22.11 实测情况 |
| --- | --- |
| 设备页协议未启动没有明显提示 | 设备页顶部会出现黄色提示条，列出未启动协议，并提供“立即启动 / 前往启动” |
| 设备测点抽屉连接参数分散、难复制 | 测点抽屉顶部已有“连接地址 / 从站号”连接卡片与“复制连接信息 / 查看连接指南” |
| 字节序文案晦涩 | 下拉项显示“ABCD 大端（默认 · 多数标准客户端）”与“CDAB 小端序（Kepware / 部分国产组态推荐）”，并有说明 |
| `doctor` 缺少运行检查 | `protoforge doctor` 已检查端口、权限、依赖、数据库可写和容器环境等 |
| Docker 只映射 8000 导致客户端连不上但无提示 | 协议页已有 Docker 环境检测与端口映射提示；文档也强调映射协议端口 |
| IEC 61850 默认端口 102 与 S7 冲突 | 默认端口已改为 1020，界面与 API 均为 1020 |
| 场景规则列表不能独立编辑 / 删除 | 场景编辑器“规则列表”已提供逐条编辑 / 删除 |

---

## 复测与提交建议

- 建议修复顺序：**UX-01（P1，测试结果可信度）→ UX-02（P2，新手最高频卡点）→ UX-03（P2，明显未翻译）→ UX-04（P2，文档一致性）→ UX-05~08（P3 文案/一致性）**。
- 每个问题修复后，建议补一条对应的前端 E2E 或后端单测：
  - UX-01：只运行 1 个协议时，`scope=protocol` 用例数应为 1，其余协议不得计入 passed。
  - UX-02：批量启动支持取消；失败项携带 detail。
  - UX-03：`/marketplace` 页面文本不得出现 `marketplace.contribute*` 原始键名。
  - UX-04：文档数字 / 端口一致性检查脚本。
  - UX-06：单协议启动确认框文案包含 `display_name`，不含内部 key。
  - UX-07：未启动时 `effective_port == default_port`。
