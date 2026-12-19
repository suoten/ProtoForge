/**
 * 各协议客户端连接注意事项（醒目标注）
 *
 * FIXED-F4: 由 MQTT 3.1.1 协议版本坑（用户 MQTTX 默认 5.0 连不上）推广而来。
 * key = 协议名（与 PROTOCOL_REGISTRY 一致），items = [zh, en] 双语数组。
 * 设备弹窗（快速创建/高级创建/编辑）在选中协议后立即展示对应条目。
 *
 * 注意：数值类内容（默认 rack/slot、端口）须与各协议 server 实现一致，改动协议默认值时同步更新。
 */
export const PROTOCOL_NOTES = {
  mqtt: {
    items: {
      zh: [
        '内置 MQTT Broker 仅支持 MQTT 3.1.1 协议，不支持 MQTT 5.0 —— MQTTX 等客户端连接时，请在连接设置中手动将 Protocol Version 选为 3.1.1（默认 5.0 会连接失败）',
        '⚠️ 「host」是 Broker 自身的监听地址（填 0.0.0.0 监听全部网卡），不是要连接的外部服务器地址——填了 EMQX 的 IP 会导致绑定失败；如需把设备数据上报到自己的 EMQX/Mosquitto/阿里云 IoT 等，在下方协议配置中填写“自定义 MQTT 服务器”地址即可，设备将以客户端身份连接并上报',
        '开启认证后客户端连接必须携带用户名密码；auth_users 支持多账号，格式为 JSON：{"user1":"pass1"}，留空则使用上方配置的单个账号',
      ],
      en: [
        'The built-in MQTT Broker only supports MQTT 3.1.1 (NOT 5.0). In MQTTX or other clients, manually set Protocol Version to 3.1.1 in connection settings (the default 5.0 will fail to connect)',
        '⚠️ "host" is the broker\'s OWN bind address (use 0.0.0.0 for all interfaces), NOT a remote server to connect to — filling in your EMQX IP will fail to bind; to report device data to your own EMQX/Mosquitto/Aliyun IoT etc., fill in the Custom MQTT Server address below and the device will connect and report as an MQTT client',
        'When auth is enabled, clients must carry username/password; auth_users supports multiple accounts as JSON: {"user1":"pass1"}; leave empty to use the single account above',
      ],
    },
  },
  modbus_tcp: {
    items: {
      zh: [
        '请求中的 Unit ID 必须与从站地址配置一致（0 或 255 通常按广播处理）',
        '502 是特权端口，直连映射时注意容器端口映射与防火墙放行',
        '布尔量（bool）点位存储在线圈区（0xxxxx）：用功能码 01 读、05 写；读保持寄存器（03）看不到它们，数值型点位才在保持寄存器区（4xxxxx）',
      ],
      en: [
        'The Unit ID in requests must match the configured slave address (0 / 255 are usually treated as broadcast)',
        'Port 502 is privileged — check container port mapping and firewall rules when connecting directly',
        'Boolean (bool) points live in the coil area (0xxxxx): read with FC 01 and write with FC 05; they are invisible to FC 03 (holding registers). Numeric points use the holding-register area (4xxxxx)',
      ],
    },
  },
  modbus_rtu: {
    items: {
      zh: [
        '波特率 / 校验位 / 停止位三项必须与主站完全一致，任一不匹配将导致帧错误',
        '串口链路上从站地址必须唯一，重复地址会引起响应冲突',
      ],
      en: [
        'Baudrate / parity / stopbits must exactly match the master, any mismatch causes frame errors',
        'Slave addresses must be unique on the serial link, duplicated addresses cause response collisions',
      ],
    },
  },
  s7: {
    items: {
      zh: [
        '本平台默认 Rack=0 / Slot=1（S7-1200/1500 语义），客户端连接参数需一致，可在协议配置中修改',
        '连接真机 S7-1200/1500 时需在 TIA Portal 中勾选“允许来自远程对象的 PUT/GET 通信访问”，否则连接被拒',
        '支持块传输（python-snap7 ≥ 3.8）：get_block_info / db_get / upload / full_upload / download 均可对 DB 使用；DB 内容与点位共享同一数据区，download 会整体替换该 DB 的数据',
      ],
      en: [
        'Default Rack=0 / Slot=1 (S7-1200/1500 semantics) — client connection parameters must match, configurable in protocol settings',
        'For real S7-1200/1500 CPUs, enable "Permit access with PUT/GET" in TIA Portal, otherwise connections are rejected',
        'Block transfer is supported (python-snap7 >= 3.8): get_block_info / db_get / upload / full_upload / download all work against DBs; DB content is the same data area points map to, and download replaces that DB\'s entire contents',
      ],
    },
  },
  opcua: {
    items: {
      zh: [
        '仿真服务器默认无加密：客户端安全策略需选 None、身份验证选 Anonymous，否则握手失败',
        '端点 URL 以服务器实际监听地址为准（可通过协议配置修改端口）',
      ],
      en: [
        'The simulated server runs without encryption: set client Security Policy to None and Authentication to Anonymous, otherwise the handshake fails',
        'Use the actual listening address for the endpoint URL (port configurable in protocol settings)',
      ],
    },
  },
  iec104: {
    items: {
      zh: [
        '标准端口 2404，主站侧遥测/遥信的公共地址（CA）与信息对象地址（IOA）需与点位配置一致',
        '主站的 k/w 等链路参数过大时注意与服务器参数匹配，避免测试窗流量差异',
      ],
      en: [
        'Standard port 2404; the common address (CA) and information object address (IOA) on the master side must match point configuration',
        'Match link parameters (k/w) between master and server to avoid test-window mismatches',
      ],
    },
  },
  dlt645: {
    items: {
      zh: [
        '请求中的表地址（12 位 BCD）必须与设备配置一致，也可以用通配地址 0xAAAAAAAAAAAA',
        '数据标识的 0x33 加解密由协议自动处理，客户端无需手工偏移',
        '设备协议配置 spec_version 可切换 1997/2007 帧集：1997 模式读命令 C=01H、数据标识 2 字节（9010 正向有功总电能、B611 A相电压、B621 A相电流、B630 有功功率、B650 功率因数、A010 最大需量），广播地址 999999999999；2007 模式 C=11H、4 字节数据标识（默认）',
      ],
      en: [
        'The meter address (12-digit BCD) in requests must match the device configuration; wildcard address 0xAAAAAAAAAAAA is also accepted',
        'The 0x33 offset for data identifiers is handled automatically by the protocol, no manual shifting needed',
        'Device protocol config spec_version switches the 1997/2007 frame set: 1997 mode reads with C=01H and 2-byte DIs (9010 total active energy, B611 phase-A voltage, B621 phase-A current, B630 active power, B650 power factor, A010 max demand), broadcast address 999999999999; 2007 mode C=11H with 4-byte DIs (default)',
      ],
    },
  },
  cjt188: {
    items: {
      zh: [
        '表地址（BCD 编码）必须与设备配置一致，地址类型（表号/用户号等）按需选择',
        '数据标识需符合 CJ/T 188-2004 附录定义，否则返回错误',
      ],
      en: [
        'The meter address (BCD encoded) must match the device configuration; choose the address type (meter No. / user No. etc.) as needed',
        'Data identifiers must follow CJ/T 188-2004 appendix definitions, otherwise errors are returned',
      ],
    },
  },
  fins: {
    items: {
      zh: [
        'UDP（9602）与 TCP（9600）默认端口不同，客户端需使用与服务端一致的模式和端口',
        'FINS 帧头中的节点地址需与实际网络配置对应',
      ],
      en: [
        'UDP (9602) and TCP (9600) use different default ports — use the same mode and port as the server side',
        'Node addresses in the FINS header must match the actual network configuration',
      ],
    },
  },
  mewtocol: {
    items: {
      zh: [
        '设备配置中的站号（protocol_config.station_number，0-255）必须与主站请求帧中的站号一致，未配置时默认为 1',
        '点位地址格式为区域+序号：字区 DT/WR/LD/FL（如 DT100），触点区 X/Y/R/T/C/L（如 R10）；float32 占用 2 个连续字，低字在前',
        '当前支持 %RD/%WD/%RC/%WC 寄存器读写命令；监视注册（%RM/%WM）与状态监控（%MS/%MG）暂不支持',
      ],
      en: [
        "The station number in the device config (protocol_config.station_number, 0-255) must match the station in master request frames; defaults to 1 when unset",
        "Point address format is area+index: word areas DT/WR/LD/FL (e.g. DT100), contact areas X/Y/R/T/C/L (e.g. R10); float32 occupies 2 consecutive words, low word first",
        "Currently supports %RD/%WD/%RC/%WC register read/write commands; monitor registration (%RM/%WM) and status monitoring (%MS/%MG) are not supported yet",
      ],
    },
  },
  mc: {
    items: {
      zh: [
        '帧格式（3E/4E）与访问目标（CPU 类型）需与客户端设置一致，默认 3E 帧',
        '软元件编号按十进制/十六进制的差异（QnA/ACPU）是常见错误源，注意与协议配置匹配',
      ],
      en: [
        'Frame format (3E/4E) and access target (CPU type) must match client settings, default is 3E frame',
        'Decimal vs hexadecimal device numbering (QnA/ACPU) is a common error source, align it with protocol configuration',
      ],
    },
  },
  bacnet: {
    items: {
      zh: [
        '标准端口 UDP 47808（0xBAC0），本机防火墙需放行',
        '跨网段访问需要配置 BBMD 或使用全局广播，单播跨路由默认不可达',
      ],
      en: [
        'Standard port is UDP 47808 (0xBAC0), local firewall must allow it',
        'Cross-subnet access requires BBMD configuration or global broadcast, plain unicast does not cross routers by default',
      ],
    },
  },
  fanuc: {
    items: {
      zh: [
        'FOCAS 以太网端口默认 8192，需在机床侧开启“嵌入式以太网”并允许 FOCAS 访问',
        '焦点通路（路径号）与实际机床多路径配置需一致',
      ],
      en: [
        'FOCAS Ethernet port defaults to 8192 — enable "Embedded Ethernet" on the machine and allow FOCAS access',
        'The path number must match the actual multi-path configuration of the machine',
      ],
    },
  },
  opcda: {
    items: {
      zh: [
        'OPC DA 基于 Windows DCOM：客户端与服务器两侧都需正确配置 DCOM 权限（身份验证/访问权限），这是最常见的连接失败原因',
        'ProgID 与服务器注册名必须一致，浏览服务器列表需要 DCOM 浏览权限',
      ],
      en: [
        'OPC DA is built on Windows DCOM: DCOM permissions (authentication / access rights) must be configured on BOTH sides, the most common cause of connection failures',
        'The ProgID must match the server registration name; browsing the server list requires DCOM browsing permissions',
      ],
    },
  },
  ab: {
    items: {
      zh: [
        'CIP 路径（槽号）必须与实际机型一致：ControlLogix 需指定 CPU 所在背板槽号',
        'MicroLogix/SLC-500 与 Logix 系列的地址寻址方式不同，注意区分',
      ],
      en: [
        'The CIP path (slot) must match the actual hardware: ControlLogix requires the CPU backplane slot number',
        'MicroLogix/SLC-500 and Logix families use different addressing schemes, keep them apart',
      ],
    },
  },
  gb28181: {
    items: {
      zh: [
        '仿真设备会主动向你配置的 SIP 平台发起 REGISTER 注册：平台国标编号、域、SIP 密码三项必须与平台侧完全一致',
        '平台侧可向设备发起 INVITE：实时点播用 s=Play，历史媒体用 s=Playback（回放）/ s=Download（下载）并在 SDP t= 中携带起止时间；下载倍速通过 INVITE 的 multipart/mixed 消息体携带 MANSRTSP（PLAY + Scale: N.N）或后续 INFO 下发，设备 200 OK 应答回带相同时间范围并按 SDP 端口发送 RTP 流，PAUSE/RESUME/SCALE 可用 INFO 控制',
      ],
      en: [
        'The simulated device actively sends REGISTER to your configured SIP platform: the platform GB ID, domain and SIP password must exactly match the platform side',
        'The platform can send INVITE to the device: s=Play for live view, s=Playback / s=Download for historical media with the time range in SDP t=; download speed is carried by multipart/mixed MANSRTSP (PLAY + Scale: N.N) inside the INVITE body or by a later INFO; the 200 OK answer echoes the same time range and RTP streams to the SDP port, with PAUSE/RESUME/SCALE controlled via INFO',
      ],
    },
  },
  custom_tcp: {
    items: {
      zh: [
        '客户端发送的帧格式（长度域/校验算法/字节序）需与模板定义完全一致，否则校验失败被丢弃',
      ],
      en: [
        'The client frame format (length field / checksum algorithm / byte order) must exactly match the template definition, otherwise frames fail checksum and are dropped',
      ],
    },
  },
  custom_udp: {
    items: {
      zh: [
        'UDP 无连接：客户端需向服务器实际监听的地址端口发送，响应地址以请求来源为准',
        '帧格式（长度域/校验算法/字节序）需与模板定义完全一致',
      ],
      en: [
        'UDP is connectionless: send to the actual listening address/port, replies go to the request source',
        'The frame format (length field / checksum algorithm / byte order) must exactly match the template definition',
      ],
    },
  },
  ads: {
    items: {
      zh: [
        'pyads 连接写法：pyads.connect("127.0.0.1.1.1", 851) —— 第一参数是 AMS NetID（本仿真器不校验内容，合法 6 段格式即可），第二参数是 AMS 目标端口（默认 851）；TCP 层自动走 48898 端口，无需手动指定',
        '点位名即 PLC 符号名：pyads read_by_name / write_by_name 直接填点位名（支持 Main.xxx 风格全限定名）；对只读点位写入会返回 ADS 错误码 1803，未知符号返回 1810',
      ],
      en: [
        'pyads usage: pyads.connect("127.0.0.1.1.1", 851) — the first argument is the AMS NetID (not validated by this simulator; any valid 6-segment form works), the second is the AMS target port (default 851); the TCP layer automatically uses port 48898',
        'Point names are PLC symbol names: pyads read_by_name / write_by_name use them directly (Main.xxx qualified names supported); writing to a read-only point returns ADS error 1803, unknown symbols return 1810',
      ],
    },
  },
  sl651: {
    items: {
      zh: [
        '本协议为「遥测站（RTU）」模拟：设备主动拨出 TCP 连接你配置的中心站（center_host/center_port），按周期发送测试报（01H 链路维持）与加报（32H 数据上报），断线自动重连；本协议没有监听端口',
        '要素编码：点位的「地址」填要素标识符的十六进制（如 39=瞬时河道水位、20=当前雨量、38=电池电压），数值按规约默认精度编码（标识符 + 高5位字节数/低3位小数位 + BCD 数据）；中心站发 3AH 查询实时数据会收到同功能码应答（F1F1 站址块 + F0F0 观测时间 + 要素）',
        '帧格式为 HEX/BCD 模式：7E7E + 地址域（上下行顺序相反）+ 密码 + 功能码 + 上下行标志及长度（长度=02H 与结束符之间的字节数）+ 02H 正文 + 结束符（上行03H/下行查询05H/确认06H）+ CRC16（X16+X15+X2+1，初值 FFFF，大端）——中心站需按此校验',
      ],
      en: [
        'This protocol simulates a telemetry station (RTU): the device dials out over TCP to your configured center station (center_host/center_port), sending test reports (01H link keepalive) and add-reports (32H data) on schedule with auto-reconnect; it has no listening port',
        'Element encoding: set the point address to the element identifier in hex (39=river stage, 20=rainfall, 38=battery voltage); values are encoded with standard precision (identifier + high5=length/low3=decimals byte + BCD data); a 3AH realtime query from the center gets a same-function-code response (F1F1 station block + F0F0 observation time + elements)',
        'Frame format is HEX/BCD mode: 7E7E + address fields (order swapped for downlink) + password + function code + direction/length flag (length counts bytes between 02H and the end marker) + 02H body + end marker (uplink 03H / downlink query 05H / ack 06H) + CRC16 (X16+X15+X2+1, init FFFF, big-endian) — the center must verify accordingly',
      ],
    },
  },
  atlas_open: {
    items: {
      zh: [
        '拧紧控制器仿真监听 TCP 4545（Atlas Copco 控制器默认端口），客户端（node-open-protocol / ToolsTalk / MES 集成）连接后必须先发 MID 0001 通信开始才能执行其他命令；MID 9999 keepalive 原样回显',
        '订阅拧紧结果：客户端发 MID 0060 订阅 last tightening，每次拧紧完成平台推送 MID 0061（23 字段定长 ASCII，转矩/角度按 x100 定点整数），客户端应回 MID 0062 应答；MID 0063 退订',
        '拧紧触发：默认需手动触发——写 tightening_trigger 点位即完成一次拧紧并推送结果；配置 auto_tighten_seconds 后按周期自动拧紧；MID 0018 选择程序、0038 选择 Job、0050 下载 VIN 均可用，程序/Job 列表来自设备配置',
      ],
      en: [
        'The simulated tightening controller listens on TCP 4545 (Atlas Copco default); clients (node-open-protocol / ToolsTalk / MES integrations) must send MID 0001 communication start first; MID 9999 keepalive is echoed as-is',
        'Tightening result subscription: send MID 0060 to subscribe to last tightening; every tightening pushes MID 0061 (23 fixed-width ASCII fields, torque/angle as x100 fixed-point integers) and the client should reply MID 0062; MID 0063 unsubscribes',
        'Tightening trigger: manual by default — write the tightening_trigger point to fire one tightening and push the result; set auto_tighten_seconds for periodic tightening; MID 0018 select pset / 0038 select job / 0050 VIN download all work, lists come from device config',
      ],
    },
  },
  sparkplug: {
    items: {
      zh: [
        '「broker_host」是要拨出连接的 MQTT Broker 地址（EMQX/Mosquitto/内置 Broker 或阿里云 IoT），不是本机监听地址——本协议没有监听端口',
        '主题结构 spBv1.0/{group_id}/NBIRTH|NDATA|NDEATH|NCMD|DCMD/{edge_node_id}：Ignition 等主机应用把 group_id 与 edge_node_id 配对即可；NBIRTH/NDATA 载荷为 Sparkplug B protobuf 二进制（MQTTX 里显示为 hex，用 Sparkplug 感知工具或 Ignition 消费）',
        '设备停止 = Broker 自动代发 NDEATH（MQTT Will）；上位机可发 NCMD rebirth 重新声明，DCMD 直接写点位值',
      ],
      en: [
        '"broker_host" is the MQTT broker to dial out to (EMQX/Mosquitto/built-in broker or Aliyun IoT), NOT a local bind address — this protocol has no listening port',
        'Topic layout spBv1.0/{group_id}/NBIRTH|NDATA|NDEATH|NCMD|DCMD/{edge_node_id}: pair group_id and edge_node_id in Ignition or other host apps; NBIRTH/NDATA payloads are Sparkplug B protobuf binary (shown as hex in MQTTX; consume with a Sparkplug-aware tool or Ignition)',
        'Stopping the device = broker publishes NDEATH via MQTT will; the host app can send NCMD rebirth to re-announce, and DCMD writes point values back',
      ],
    },
  },
  dlt698: {
    items: {
      zh: [
        '帧格式（native，无第二个 68H）：68H + L(2B 小端，L=总帧长-2) + 控制域 C + 地址域 A（SA特征 + 服务器地址 + 客户机地址 CA）+ HCS(2B) + APDU + FCS(2B) + 16H；HCS/FCS 为 CRC16（poly 0x8408 反射、初值 FFFF、异或输出 FFFF，低字节在前），已按 4 组公开真实抓帧逐字节校准——主站需按此校验',
        '内置对象可直接 GET：OI 4000 attr02=时钟（date-time）、OI 4001 attr02=通信地址、OI 0010 电能量（attr02 总及费率数组 x0.01 kWh、attr04 扩展精度数组 x0.0001、attr03/05 换算单位）、OI 2000 attr02=三相电压（x10）、OI 2001 attr02=三相电流（x1000）；点位「地址」填 8 位十六进制 OAD（如 00400200），GET 返回 long-unsigned（16位）/double-long-unsigned（32位）/octet-string（字符串）',
        '支持 GET Normal/List、SET/ACTION Normal 写点位、+33H 扰码回显（应答同扰码标志）、按 SA 地址匹配设备（单设备时宽松匹配）；地址线上字节为 BCD 显示对倒序（如 28417891 → 91 78 41 28）；GetRequestRecord/分帧/安全模式 1-4 未实现（不响应）；SET/ACTION 应答形态为帧级推断，欢迎用真实主站回报',
      ],
      en: [
        'Frame format (native, no second 68H): 68H + L (2B little-endian, L = total bytes - 2) + control C + address A (SA-feature + server address + client CA) + HCS (2B) + APDU + FCS (2B) + 16H; HCS/FCS are CRC16 (poly 0x8408 reflected, init FFFF, xorout FFFF, low byte first), byte-exact calibrated on 4 real captures — masters must verify accordingly',
        'Built-in objects are directly GET-able: OI 4000 attr02 = clock (date-time), OI 4001 attr02 = comm address, OI 0010 energy (attr02 total+tariff array x0.01 kWh, attr04 extended precision x0.0001, attr03/05 scaler-unit), OI 2000 attr02 = three-phase voltage (x10), OI 2001 attr02 = current (x1000); set the point address to an 8-hex-digit OAD (e.g. 00400200); GET returns long-unsigned (16-bit) / double-long-unsigned (32-bit) / octet-string (strings)',
        'GET Normal/List, SET/ACTION Normal point writes and +33H scrambling echo (response keeps the scramble flag) are supported; devices are matched by SA address (lenient match with a single device); address bytes are BCD display pairs reversed (28417891 -> 91 78 41 28); GetRequestRecord / fragmentation / security modes 1-4 are not implemented (no reply); SET/ACTION response shape is frame-level inference — please report with a real master',
      ],
    },
  },
  gdw1376: {
    items: {
      zh: [
        '本协议为「用电信息采集终端/集中器」模拟：设备主动拨出 TCP 连接主站前置机（center_host/center_port），连接后首帧发送 AFN=02 F1 登录，按 heartbeat_interval 周期发送 AFN=02 F3 心跳，断线自动重连并重新登录；本协议没有监听端口',
        '地址域 A：A1 行政区划码（region_code，4 位 BCD，低位字节在前：4403 → 03 44）+ A2 终端地址（terminal_addr，1-65535 小端 2 字节）+ A3 主站地址（终端发起帧 MSA=0，应答帧回显主站 MSA）；帧格式 68 + L(2B 重复，低 2 位 = 0b10 协议标识) + C + A + AFN + SEQ + 用户数据 + CS + 16，CS 为控制域起算术和 mod 256，已按 8 帧公开真实抓帧逐字节校准',
        '应答能力：AFN=01 复位 / AFN=04 设置参数（参数体去除 16B PW 后存储）/ AFN=05 控制命令 → AFN=00 确认（Tp 时间标签随请求回送）；AFN=0A 查询参数 → 原样回送已存参数体；AFN=0C F129 抄表 → 返回正向有功电能示值（energy_kwh 点位优先，总 + 费率 60/20/10/10% 拆分）；其余 AFN（0D 历史/0E 事件/09 配置等）回 AFN=00 F2 否认；ACD/EC 事件上报与 PW 认证未实现',
      ],
      en: [
        'This protocol simulates a metering terminal/DCU: the device dials out over TCP to your master front-end (center_host/center_port), sends AFN=02 F1 login as the first frame after connecting, AFN=02 F3 heartbeat every heartbeat_interval, and reconnects + re-logins automatically; it has no listening port',
        'Address domain A: A1 region code (region_code, 4 BCD digits, low byte first: 4403 -> 03 44) + A2 terminal address (terminal_addr, 1-65535, little-endian 2 bytes) + A3 master address (MSA=0 in terminal-initiated frames, echoed from the master in responses); frame = 68 + L (2B duplicated, low 2 bits = 0b10 protocol flag) + C + A + AFN + SEQ + user data + CS + 16, CS is the arithmetic sum from the control byte mod 256, byte-exact calibrated on 8 real captures',
        'Answer capability: AFN=01 reset / AFN=04 set-params (param body stored after stripping the 16-byte PW) / AFN=05 control → AFN=00 confirm (Tp echoed when present); AFN=0A query-params → raw echo of the stored body; AFN=0C F129 meter reading → active energy (energy_kwh point overrides the static value live; total + tariffs split 60/20/10/10%); other AFNs (0D history / 0E events / 09 config) get AFN=00 F2 deny; ACD/EC event reporting and PW authentication are not implemented',
      ],
    },
  },
}

/** 设备数据外送（协议外）通用提示：连接引导中说明转发能力 */
export const DATA_FORWARD_NOTE = {
  zh: '以上协议中仿真设备均为“被访问的服务端”模型（由你的主站/网关连接设备）。若需要把设备数据主动推送到你自己的 HTTP 服务器，可使用平台的数据转发功能；MQTT 设备则可直接在协议配置中填写自定义 MQTT 服务器。',
  en: 'In the protocols above the simulated devices are server-side models (your master/gateway connects to the device). To push device data to your own HTTP server, use the platform data-forwarding feature; MQTT devices can report directly to a custom MQTT server via protocol config.',
}
