import asyncio

import pytest

from protoforge.protocols.gb28181.server import GB28181Device, GB28181Server


def test_gb28181_device_register():
    device = GB28181Device(
        device_id="34020000001320000001",
        server_id="34020000002000000001",
        host="127.0.0.1",
        port=5061,
    )
    msg = device.make_register_request()
    assert "REGISTER" in msg
    assert "34020000001320000001" in msg
    assert "SIP/2.0" in msg


def test_gb28181_catalog_response():
    device = GB28181Device(
        device_id="34020000001320000001",
        server_id="34020000002000000001",
        host="127.0.0.1",
        port=5061,
    )
    xml = device.make_catalog_response("100")
    assert "Catalog" in xml
    assert "34020000001320000001" in xml
    assert "100" in xml


def test_gb28181_heartbeat_response():
    device = GB28181Device(
        device_id="34020000001320000001",
        server_id="34020000002000000001",
        host="127.0.0.1",
        port=5061,
    )
    xml = device.make_heartbeat_response("200")
    assert "Keepalive" in xml
    assert "OK" in xml


def test_gb28181_server_config_schema():
    server = GB28181Server()
    schema = server.get_config_schema()
    assert "properties" in schema
    assert "port" in schema["properties"]
    assert schema["properties"]["port"]["default"] == 5060


def test_gb28181_multichannel_catalog():
    """NVR 多通道：Catalog 返回全部子通道 + ParentID（issue #41 A1）"""
    device = GB28181Device(
        device_id="34020000001180000001",
        server_id="34020000002000000001",
        host="127.0.0.1",
        port=5061,
    )
    device.setup_channels(None, 3, domain_code="3402000000")
    xml = device.make_catalog_response("100", channels=device.channels)
    assert "<SumNum>3</SumNum>" in xml
    assert "34020000001320000001" in xml
    assert "34020000001320000003" in xml
    assert "<ParentID>34020000001180000001</ParentID>" in xml
    assert '<DeviceList Num="3">' in xml


def test_gb28181_multichannel_explicit_ids_and_status():
    """显式通道列表 + 通道状态（issue #41 A2）"""
    device = GB28181Device(
        device_id="34020000001180000001",
        server_id="34020000002000000001",
        host="127.0.0.1",
        port=5061,
    )
    device.setup_channels(
        [{"device_id": "34020000001320000099", "name": "Cam-A", "status": "OFF"}],
        None, domain_code="3402000000",
    )
    assert device.find_channel("34020000001320000099")["status"] == "OFF"
    xml = device.make_catalog_response("1", channels=device.channels)
    assert "<Status>OFF</Status>" in xml
    assert "<SumNum>1</SumNum>" in xml


def test_gb28181_record_info_response():
    """录像检索响应（issue #41 B1）"""
    device = GB28181Device(
        device_id="34020000001180000001",
        server_id="34020000002000000001",
        host="127.0.0.1",
        port=5061,
    )
    xml = device.make_record_info_response("42", "34020000001320000001", "Cam-1",
                                           "2024-01-01T08:00:00", "2024-01-01T09:00:00")
    assert "<CmdType>RecordInfo</CmdType>" in xml
    assert "<SN>42</SN>" in xml
    assert "<StartTime>2024-01-01T08:00:00</StartTime>" in xml
    assert "<EndTime>2024-01-01T09:00:00</EndTime>" in xml


def test_gb28181_sdp_playback_parse():
    """回放 INVITE 的 SDP：s=Playback + t=时间范围（issue #41 B2）"""
    server = GB28181Server()
    sdp = (
        "v=0\r\n"
        "o=34020000001320000001 0 0 IN IP4 192.168.1.10\r\n"
        "s=Playback\r\n"
        "u=34020000001320000001\r\n"
        "c=IN IP4 192.168.1.10\r\n"
        "t=1704067200 1704070800\r\n"
        "m=video 15000 RTP/AVP 96 97 98\r\n"
    )
    info = server._parse_sdp(sdp)
    assert info["session"] == "Playback"
    assert info["time_start"] == 1704067200
    assert info["time_end"] == 1704070800
    assert info["media_port"] == 15000
    assert info["media_ip"] == "192.168.1.10"


def test_gb28181_sdp_answer_playback_range():
    """SDP 应答在回放时回带真实时间范围"""
    device = GB28181Device(
        device_id="34020000001320000001",
        server_id="34020000002000000001",
        host="127.0.0.1",
        port=5061,
    )
    sdp = device.make_sdp_answer("192.168.1.10", 15000, "0000000001",
                                 session="Playback", time_range=(1704067200, 1704070800))
    assert "s=Playback" in sdp
    assert "t=1704067200 1704070800" in sdp
    assert "y=0000000001" in sdp
    # 实时点播保持 t=0 0
    sdp_live = device.make_sdp_answer("192.168.1.10", 15000, "0000000001", session="Play")
    assert "t=0 0" in sdp_live


def test_gb28181_resolve_target_by_channel():
    """INVITE 按通道 ID 路由到 NVR 设备（issue #41 A3）"""
    server = GB28181Server()
    device = GB28181Device(
        device_id="34020000001180000001",
        server_id="34020000002000000001",
        host="127.0.0.1",
        port=5061,
    )
    device._protoforge_device_id = "nvr-1"
    device.setup_channels(None, 2, domain_code="3402000000")
    server._gb_devices["nvr-1"] = device

    gb, ch = server._resolve_target("34020000001320000002")
    assert gb is device
    assert ch is not None and ch["device_id"] == "34020000001320000002"

    gb2, ch2 = server._resolve_target("34020000001180000001")
    assert gb2 is device and ch2 is None

    gb3, ch3 = server._resolve_target("34020000001329999999")
    assert gb3 is None and ch3 is None


def test_gb28181_mansrtsp_command_parse():
    """MANSRTSP 回放控制解析（issue #41 B3）"""
    info = GB28181Server.parse_mansrtsp_command("PAUSE MANSRTSP/1.0\r\nCSeq: 2\r\n")
    assert info["command"] == "PAUSE"
    info2 = GB28181Server.parse_mansrtsp_command("PLAY MANSRTSP/1.0\r\nCSeq: 3\r\nRange: npt=100.0-\r\n")
    assert info2["command"] == "PLAY"
    assert "npt=100.0" in info2["range"]
    info3 = GB28181Server.parse_mansrtsp_command("SCALE MANSRTSP/1.0\r\nCSeq: 4\r\nScale: 4.0\r\n")
    assert info3["command"] == "SCALE"
    assert info3["scale"] == 4.0


def test_gb28181_rtp_pause_resume_scale():
    """RTP 流暂停/恢复/倍速（issue #41 B3 配套）"""
    from protoforge.protocols.gb28181.rtp_streamer import RtpStreamer

    streamer = RtpStreamer(dest_ip="127.0.0.1", dest_port=6000, ssrc=1,
                           width=352, height=288, fps=25)
    assert not streamer.paused
    streamer.pause()
    assert streamer.paused
    streamer.resume()
    assert not streamer.paused
    streamer.set_scale(4.0)
    streamer.set_scale(-1)  # 非法值被忽略，不抛异常


def test_gb28181_sdp_answer_download_range():
    """SDP 应答在下载（s=Download）时同样回带真实时间范围（v1.19.0 历史媒体下载）"""
    device = GB28181Device(
        device_id="34020000001320000001",
        server_id="34020000002000000001",
        host="127.0.0.1",
        port=5061,
    )
    sdp = device.make_sdp_answer("192.168.1.10", 15000, "0000000001",
                                 session="Download", time_range=(1704067200, 1704070800))
    assert "s=Download" in sdp
    assert "t=1704067200 1704070800" in sdp


def test_gb28181_mansrtsp_play_with_scale():
    """下载倍速经 INFO MANSRTSP PLAY + Scale 下发（GB28181 历史媒体下载惯例）"""
    info = GB28181Server.parse_mansrtsp_command("PLAY MANSRTSP/1.0\r\nScale: 4.0\r\n")
    assert info["command"] == "PLAY"
    assert info["scale"] == 4.0


def test_gb28181_invite_download_e2e():
    """s=Download INVITE 全链路：UDP INVITE（multipart/mixed: SDP + MANSRTSP 下载倍速）
    → 100 Trying → 200 OK（SDP 应答回带 s=Download + t= 时间范围，倍速记录到会话）。

    本机（Windows + Python 3.11）实测两种 UDP 陷阱：ProactorEventLoop 的 datagram
    endpoint 收不到环回包；blocking socket 客户端收 asyncio 服务器的回复存在丢包。
    故测试期间切到 SelectorEventLoop，客户端用 asyncio datagram endpoint 收发，
    端口探测用 TCP socket（结束后恢复原事件循环策略）。
    """
    import socket

    from protoforge.models.device import DeviceConfig

    async def scenario():
        server = GB28181Server()
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)  # TCP 探测端口，避免 UDP 探测残留系统状态
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        await server.start({"host": "127.0.0.1", "port": port})
        try:
            for _ in range(50):  # 等 UDP transport 就绪（sendto 早于绑定会丢包）
                if server._transport is not None:
                    break
                await asyncio.sleep(0.1)
            await server.create_device(DeviceConfig(
                id="cam-dl",
                name="Download Camera",
                protocol="gb28181",
                points=[],
                protocol_config={"device_id": "34020000001320000001",
                                 "sip_server_addr": "", "sip_server_port": port},
            ))
            await asyncio.sleep(0.1)

            sdp = (
                "v=0\r\n"
                "o=34020000002000000001 0 0 IN IP4 192.168.1.10\r\n"
                "s=Download\r\n"
                "u=34020000001320000001\r\n"
                "c=IN IP4 192.168.1.10\r\n"
                "t=1704067200 1704070800\r\n"
                "m=video 15000 RTP/AVP 96 97 98\r\n"
            )
            body = (
                "--gb Boundary\r\n"
                "Content-Type: Application/SDP\r\n\r\n"
                + sdp +
                "--gb Boundary\r\n"
                "Content-Type: Application/MANSRTSP\r\n\r\n"
                "PLAY MANSRTSP/1.0\r\nScale: 4.0\r\n"
                "--gb Boundary--\r\n"
            )
            invite = (
                "INVITE sip:34020000001320000001@34020000002000000001 SIP/2.0\r\n"
                "Via: SIP/2.0/UDP 192.168.1.10:5060;rport;branch=z9hG4bKdl001\r\n"
                "From: <sip:34020000002000000001@34020000002000000001>;tag=dlfrom\r\n"
                "To: <sip:34020000001320000001@34020000002000000001>\r\n"
                "Call-ID: dl-call-1\r\n"
                "CSeq: 20 INVITE\r\n"
                "Content-Type: multipart/mixed;boundary=gb Boundary\r\n"
                f"Content-Length: {len(body.encode('utf-8'))}\r\n\r\n"
                + body
            )

            class _SipClient(asyncio.DatagramProtocol):
                def __init__(self):
                    self.transport = None
                    self.queue = asyncio.Queue()

                def connection_made(self, transport):
                    self.transport = transport

                def datagram_received(self, data, addr):
                    self.queue.put_nowait(data)

                def error_received(self, exc):
                    pass

            loop = asyncio.get_running_loop()
            client = _SipClient()
            client_transport, _ = await loop.create_datagram_endpoint(
                lambda: client, local_addr=("127.0.0.1", 0))
            client_transport.sendto(invite.encode("utf-8"), ("127.0.0.1", port))

            # 100 Trying -> 200 OK
            responses = []
            try:
                for _ in range(2):
                    data = await asyncio.wait_for(client.queue.get(), timeout=5)
                    responses.append(data.decode("utf-8", errors="replace"))
            finally:
                client_transport.close()

            ok = next((r for r in responses if r.startswith("SIP/2.0 200 OK")), None)
            assert ok, f"no 200 OK: {[r.splitlines()[0] for r in responses]}"
            assert "s=Download" in ok
            assert "t=1704067200 1704070800" in ok
            assert "m=video" in ok

            gb = server._gb_devices["cam-dl"]
            assert gb._invite_session == "Download"
            assert gb._invite_scale == 4.0  # multipart/mixed 中的 MANSRTSP 下载倍速
        finally:
            await asyncio.wait_for(server.stop(), timeout=10)

    policy = asyncio.get_event_loop_policy()
    try:
        if hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        asyncio.run(scenario())
    finally:
        asyncio.set_event_loop_policy(policy)




def test_gb28181_setup_channels_defaults():
    """channel_count 自动生成：ID 规则 = 域码 + 132 + 7位序号"""
    device = GB28181Device(
        device_id="34020000001180000001",
        server_id="34020000002000000001",
        host="127.0.0.1",
        port=5061,
    )
    device.setup_channels(None, 16, domain_code="3402000000")
    assert len(device.channels) == 16
    assert device.channels[0]["device_id"] == "34020000001320000001"
    assert device.channels[15]["device_id"] == "34020000001320000016"
    assert device.find_channel("34020000001320000016")["status"] == "ON"
    # 未配置通道时保持单通道行为（目录返回设备自身）
    device2 = GB28181Device(
        device_id="34020000001320000001",
        server_id="34020000002000000001",
        host="127.0.0.1",
        port=5061,
    )
    xml = device2.make_catalog_response("100")
    assert "<SumNum>1</SumNum>" in xml
