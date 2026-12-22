"""IEC 61850 SCL/ICD/CID/SCD 导入单元与集成测试。"""

import json
from types import SimpleNamespace

import pytest

from protoforge.iec61850_scl import (
    SCLParseError,
    build_report,
    ied_to_template,
    parse_scl,
    parse_scl_file,
    scl_to_template,
)
from protoforge.models.device import DeviceConfig, PointConfig

# ---------------------------------------------------------------------------
#  测试用 SCL 固件（带 SCL 命名空间，覆盖嵌套 SDO/DAType/Enum/跳过原因）
# ---------------------------------------------------------------------------

SAMPLE_SCL = """<?xml version="1.0" encoding="UTF-8"?>
<SCL xmlns="http://www.iec.ch/61850/2003/SCL" version="2007" revision="B">
  <Header id="PF-TEST" version="1" revision="2" toolID="ProtoForgeTest"/>
  <IED name="IED1" desc="线路保护测控装置" manufacturer="ProtoForge" type="PF-100" configVersion="1.0">
    <AccessPoint name="AP1">
      <Server>
        <LDevice inst="LD0" desc="保护">
          <LN0 lnClass="LLN0" inst="" lnType="LLN0_TYPE">
            <DOI name="Mod"><DAI name="stVal" desc="运行模式"/></DOI>
          </LN0>
          <LN lnClass="MMXU" inst="1" lnType="MMXU_TYPE">
            <DOI name="PhV">
              <SDI name="units"><DAI name="SIUnit"><Val>V</Val></DAI></SDI>
              <SDI name="phsA">
                <SDI name="cVal"><SDI name="mag"><DAI name="f" desc="A相电压"/></SDI></SDI>
              </SDI>
            </DOI>
          </LN>
          <LN lnClass="XCBR" inst="1" lnType="XCBR_TYPE">
            <DOI name="Pos"><DAI name="d"><Val>断路器位置</Val></DAI></DOI>
          </LN>
          <LN lnClass="GGIO" inst="1" lnType="GGIO_TYPE"/>
          <LN lnClass="BROKEN" inst="1" lnType="MISSING_TYPE"/>
          <LN lnClass="CUST" inst="1" lnType="CUST_TYPE"/>
        </LDevice>
        <LDevice inst="LD1">
          <LN lnClass="MMXU" inst="1" lnType="MMXU_TYPE"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <IED name="IED2" desc="合并单元" manufacturer="OtherCo" type="MU-200" configVersion="2.1">
    <AccessPoint name="AP1">
      <Server>
        <LDevice inst="MU01">
          <LN lnClass="GGIO" inst="1" lnType="GGIO_TYPE"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <DataTypeTemplates>
    <LNodeType id="LLN0_TYPE" lnClass="LLN0">
      <DO name="Mod" type="ENC_MOD"/>
      <DO name="Beh" type="ENS_BEH"/>
    </LNodeType>
    <LNodeType id="MMXU_TYPE" lnClass="MMXU">
      <DO name="PhV" type="WYE_TYPE"/>
      <DO name="A" type="CMV_TYPE"/>
    </LNodeType>
    <LNodeType id="XCBR_TYPE" lnClass="XCBR">
      <DO name="Pos" type="DPC_TYPE"/>
      <DO name="OpCnt" type="INS_TYPE"/>
    </LNodeType>
    <LNodeType id="GGIO_TYPE" lnClass="GGIO">
      <DO name="Ind" type="SPS_TYPE"/>
      <DO name="SPCSO" type="SPC_TYPE"/>
    </LNodeType>
    <LNodeType id="CUST_TYPE" lnClass="CUST">
      <DO name="Mystery" type="MYSTERY_DO"/>
      <DO name="Loop" type="LOOP_DO"/>
    </LNodeType>
    <DOType id="ENC_MOD" cdc="ENC">
      <DA name="stVal" bType="Enum" type="BehEnum" fc="ST"/>
      <DA name="q" bType="Quality" fc="ST"/>
      <DA name="t" bType="Timestamp" fc="ST"/>
    </DOType>
    <DOType id="ENS_BEH" cdc="ENS">
      <DA name="stVal" bType="Enum" type="BehEnum" fc="ST"/>
    </DOType>
    <DOType id="WYE_TYPE" cdc="WYE">
      <SDO name="phsA" type="CMV_TYPE"/>
      <DA name="d" bType="VisString255" fc="DC"/>
    </DOType>
    <DOType id="CMV_TYPE" cdc="CMV">
      <DA name="cVal" bType="Struct" type="Vector_TYPE" fc="MX"/>
      <DA name="q" bType="Quality" fc="MX"/>
      <DA name="t" bType="Timestamp" fc="MX"/>
    </DOType>
    <DOType id="DPC_TYPE" cdc="DPC">
      <DA name="stVal" bType="Dbpos" fc="CO"/>
      <DA name="Oper" bType="Struct" type="Oper_TYPE" fc="CO"/>
    </DOType>
    <DOType id="INS_TYPE" cdc="INS">
      <DA name="stVal" bType="INT32" fc="ST"/>
    </DOType>
    <DOType id="SPS_TYPE" cdc="SPS">
      <DA name="stVal" bType="BOOLEAN" fc="ST"/>
    </DOType>
    <DOType id="SPC_TYPE" cdc="SPC">
      <DA name="stVal" bType="BOOLEAN" fc="CO"/>
    </DOType>
    <DOType id="MYSTERY_DO" cdc="XYZ">
      <DA name="raw" bType="Octet99" fc="MX"/>
      <DA name="stVal" bType="INT16" fc="ST"/>
    </DOType>
    <DOType id="LOOP_DO" cdc="LOOP">
      <SDO name="self" type="LOOP_DO"/>
    </DOType>
    <DAType id="Vector_TYPE">
      <BDA name="mag" bType="Struct" type="Analog_VALUE"/>
    </DAType>
    <DAType id="Analog_VALUE">
      <BDA name="f" bType="FLOAT32"/>
      <BDA name="i" bType="INT32"/>
    </DAType>
    <DAType id="Oper_TYPE">
      <BDA name="ctlVal" bType="BOOLEAN"/>
      <BDA name="origin" bType="Struct" type="Origin_TYPE"/>
    </DAType>
    <DAType id="Origin_TYPE">
      <BDA name="orCat" bType="Enum" type="OrCatEnum"/>
    </DAType>
    <EnumType id="BehEnum">
      <EnumVal ord="1" value="on"/>
      <EnumVal ord="2" value="blocked"/>
    </EnumType>
    <EnumType id="OrCatEnum">
      <EnumVal ord="0" value="not-supported"/>
      <EnumVal ord="3" value="remote-control"/>
    </EnumType>
  </DataTypeTemplates>
</SCL>
"""


def _mini_scl(
    ied_name: str = "IED1",
    btype: str = "BOOLEAN",
    type_id: str = "",
    fc: str = "ST",
    extra_templates: str = "",
) -> str:
    type_attr = f' type="{type_id}"' if type_id else ""
    return f"""<?xml version="1.0"?>
<SCL xmlns="http://www.iec.ch/61850/2003/SCL">
  <IED name="{ied_name}" manufacturer="Acme" type="Mini">
    <AccessPoint name="AP1"><Server><LDevice inst="LD0">
      <LN lnClass="GGIO" inst="1" lnType="LNT"/>
    </LDevice></Server></AccessPoint>
  </IED>
  <DataTypeTemplates>
    <LNodeType id="LNT" lnClass="GGIO"><DO name="Ind" type="DOT"/></LNodeType>
    <DOType id="DOT" cdc="SPS">
      <DA name="stVal" bType="{btype}"{type_attr} fc="{fc}"/>
    </DOType>
    {extra_templates}
  </DataTypeTemplates>
</SCL>"""


# ---------------------------------------------------------------------------
#  解析模型
# ---------------------------------------------------------------------------


class TestParseSCL:
    def test_namespaced_document_structure(self):
        doc = parse_scl(SAMPLE_SCL, source_name="sample.icd")
        assert doc.source == "sample.icd"
        assert doc.header == {"id": "PF-TEST", "version": "1", "revision": "2",
                              "toolID": "ProtoForgeTest"}
        assert doc.ied_names == ["IED1", "IED2"]

        ied1 = doc.get_ied("ied1")  # 大小写不敏感
        assert ied1 is not None
        assert ied1.name == "IED1"
        assert ied1.description == "线路保护测控装置"
        assert ied1.manufacturer == "ProtoForge"
        assert ied1.model == "PF-100"
        assert ied1.config_version == "1.0"
        assert ied1.logical_devices == ["LD0", "LD1"]
        assert ied1.logical_nodes == 7
        assert len(ied1.points) == 29
        assert len(ied1.skipped) == 3

        ied2 = doc.get_ied("IED2")
        assert ied2 is not None
        assert ied2.logical_devices == ["MU01"]
        assert ied2.logical_nodes == 1
        assert len(ied2.points) == 2
        assert ied2.skipped == []
        assert doc.get_ied("NOPE") is None

    def test_without_namespace(self):
        xml = _mini_scl().replace(' xmlns="http://www.iec.ch/61850/2003/SCL"', "")
        doc = parse_scl(xml)
        assert doc.ied_names == ["IED1"]
        assert len(doc.ieds[0].points) == 1
        assert doc.ieds[0].points[0]["address"] == "LD0/GGIO1.Ind.stVal"

    def test_invalid_xml(self):
        with pytest.raises(SCLParseError, match="invalid XML"):
            parse_scl("<SCL><IED></SCL>")

    def test_wrong_root(self):
        with pytest.raises(SCLParseError, match="not an SCL document"):
            parse_scl("<HTML><BODY/></HTML>")

    def test_missing_datatypetemplates(self):
        xml = """<SCL><IED name="A"><AccessPoint name="AP"><Server>
          <LDevice inst="LD0"><LN lnClass="GGIO" inst="1" lnType="T"/>
          </LDevice></Server></AccessPoint></IED></SCL>"""
        doc = parse_scl(xml)
        ied = doc.ieds[0]
        assert ied.points == []
        assert ied.skipped == [{"address": "LD0/GGIO1",
                                "reason": "missing LNodeType 'T'"}]

    def test_ied_without_ldevice(self):
        xml = '<SCL><IED name="EMPTY"><AccessPoint name="AP1"/></IED></SCL>'
        doc = parse_scl(xml)
        ied = doc.ieds[0]
        assert ied.points == []
        assert ied.skipped == [{"address": "EMPTY",
                                "reason": "no AccessPoint/Server/LDevice found"}]

    def test_missing_dotype_and_datype(self):
        xml = """<SCL>
          <IED name="A"><AccessPoint name="AP"><Server><LDevice inst="LD0">
            <LN lnClass="GGIO" inst="1" lnType="T"/>
          </LDevice></Server></AccessPoint></IED>
          <DataTypeTemplates>
            <LNodeType id="T" lnClass="GGIO">
              <DO name="MissingDo" type="NO_DO"/>
              <DO name="BadStruct" type="HAS_STRUCT"/>
            </LNodeType>
            <DOType id="HAS_STRUCT" cdc="SPS">
              <DA name="val" bType="Struct" type="NO_DATYPE" fc="MX"/>
              <DA name="empty" bType="Struct" fc="MX"/>
            </DOType>
          </DataTypeTemplates>
        </SCL>"""
        doc = parse_scl(xml)
        reasons = doc.ieds[0].skip_reasons
        assert reasons.get("missing DOType 'NO_DO'") == 1
        assert reasons.get("missing DAType 'NO_DATYPE'") == 1
        assert reasons.get("Struct DA without DAType reference") == 1

    def test_duplicate_address_skipped(self):
        xml = """<SCL>
          <IED name="A"><AccessPoint name="AP"><Server>
            <LDevice inst="LD0">
              <LN lnClass="GGIO" inst="1" lnType="T"/>
              <LN lnClass="GGIO" inst="1" lnType="T"/>
            </LDevice>
          </Server></AccessPoint></IED>
          <DataTypeTemplates>
            <LNodeType id="T" lnClass="GGIO"><DO name="Ind" type="D"/></LNodeType>
            <DOType id="D" cdc="SPS"><DA name="stVal" bType="BOOLEAN" fc="ST"/></DOType>
          </DataTypeTemplates>
        </SCL>"""
        doc = parse_scl(xml)
        ied = doc.ieds[0]
        assert len(ied.points) == 1
        assert ied.skipped == [{"address": "LD0/GGIO1.Ind.stVal",
                                "reason": "duplicate address"}]

    def test_parse_file_with_bom(self, tmp_path):
        f = tmp_path / "device.icd"
        f.write_bytes(b"\xef\xbb\xbf" + SAMPLE_SCL.encode("utf-8"))
        doc = parse_scl_file(f)
        assert doc.ied_names == ["IED1", "IED2"]

    def test_parse_file_errors(self, tmp_path):
        with pytest.raises(SCLParseError, match="cannot read"):
            parse_scl_file(tmp_path / "missing.icd")
        bad = tmp_path / "bad.icd"
        bad.write_text("<broken", encoding="utf-8")
        with pytest.raises(SCLParseError, match="invalid XML"):
            parse_scl_file(bad)


# ---------------------------------------------------------------------------
#  模板转换
# ---------------------------------------------------------------------------


class TestTemplateConversion:
    @pytest.fixture
    def ied1(self):
        doc = parse_scl(SAMPLE_SCL, source_name="sample.icd")
        return doc, doc.get_ied("IED1")

    @pytest.fixture
    def tpl1(self, ied1):
        doc, ied = ied1
        return ied_to_template(ied, doc)

    def test_template_metadata(self, tpl1):
        assert tpl1["id"] == "iec61850-scl-ied1"
        assert tpl1["name"] == "线路保护测控装置"
        assert tpl1["protocol"] == "iec61850"
        assert tpl1["manufacturer"] == "ProtoForge"
        assert tpl1["model"] == "PF-100"
        assert tpl1["protocol_config"] == {"ied_name": "IED1"}
        assert tpl1["tags"] == ["iec61850", "scl", "protoforge"]
        assert "sample.icd" in tpl1["notes"]
        assert "logical nodes: 7" in tpl1["notes"]

    def test_addresses_and_multild_names(self, tpl1):
        addresses = {p["address"] for p in tpl1["points"]}
        assert "LD0/MMXU1.PhV.phsA.cVal.mag.f" in addresses
        assert "LD0/MMXU1.PhV.phsA.cVal.mag.i" in addresses
        assert "LD0/XCBR1.Pos.Oper.ctlVal" in addresses
        assert "LD0/XCBR1.Pos.Oper.origin.orCat" in addresses
        assert "LD1/MMXU1.A.cVal.mag.f" in addresses
        # LLN0 地址格式
        assert "LD0/LLN0.Mod.stVal" in addresses

        # 多 LD 时点名带 LD 前缀，且全局唯一
        names = [p["name"] for p in tpl1["points"]]
        assert len(names) == len(set(names))
        assert "ld0_mmxu1_phv_phsa_cval_mag_f" in names
        assert "ld1_mmxu1_a_cval_mag_f" in names
        assert all(len(n) <= 64 for n in names)

    def test_single_ld_names_have_no_ld_prefix(self):
        doc = parse_scl(_mini_scl())
        tpl = ied_to_template(doc.ieds[0], doc)
        assert tpl["points"][0]["name"] == "ggio1_ind_stval"

    def test_description_and_unit_from_doi(self, tpl1):
        by_addr = {p["address"]: p for p in tpl1["points"]}
        measurement = by_addr["LD0/MMXU1.PhV.phsA.cVal.mag.f"]
        assert measurement["unit"] == "V"
        assert measurement["description"] == "A相电压"

        # DOI 下 <DAI name="d"><Val>...</Val> 作为 DO 描述回退到叶子
        breaker = by_addr["LD0/XCBR1.Pos.stVal"]
        assert breaker["description"] == "断路器位置"

        # INNER 没有描述时回退为 LN.DO 路径
        assert by_addr["LD0/LLN0.Mod.q"]["description"] == "LLN0.Mod.q"

        # DAI desc 覆盖
        assert by_addr["LD0/LLN0.Mod.stVal"]["description"] == "运行模式"

    def test_access_and_generators(self, tpl1):
        by_addr = {p["address"]: p for p in tpl1["points"]}

        measurement = by_addr["LD0/MMXU1.PhV.phsA.cVal.mag.f"]
        assert measurement["data_type"] == "float32"
        assert measurement["access"] == "r"
        assert measurement["generator_type"] == "random_walk"
        assert measurement["min_value"] == 0
        assert measurement["max_value"] == 100
        assert measurement["generator_config"] == {"step_size": 1}

        # CO 控制量可写、固定初值
        breaker = by_addr["LD0/XCBR1.Pos.stVal"]
        assert breaker["access"] == "rw"
        assert breaker["generator_type"] == "fixed"
        assert breaker["fixed_value"] == 0
        assert breaker["value_map"] == {
            "0": "intermediate", "1": "off", "2": "on", "3": "bad",
        }

        control_bool = by_addr["LD0/GGIO1.SPCSO.stVal"]
        assert control_bool["data_type"] == "bool"
        assert control_bool["access"] == "rw"
        assert control_bool["fixed_value"] is False

        status_bool = by_addr["LD0/GGIO1.Ind.stVal"]
        assert status_bool["access"] == "r"
        assert status_bool["fixed_value"] is False

        # DC 配置字符串只读
        desc_attr = by_addr["LD0/MMXU1.PhV.d"]
        assert desc_attr["data_type"] == "string"
        assert desc_attr["access"] == "r"
        assert desc_attr["fixed_value"] == ""

    def test_enum_and_value_maps(self, tpl1):
        by_addr = {p["address"]: p for p in tpl1["points"]}
        mod = by_addr["LD0/LLN0.Mod.stVal"]
        assert mod["data_type"] == "int16"
        assert mod["value_map"] == {"1": "on", "2": "blocked"}

        origin = by_addr["LD0/XCBR1.Pos.Oper.origin.orCat"]
        assert origin["value_map"] == {"0": "not-supported", "3": "remote-control"}

        # 无引用枚举的普通数值不应带 value_map
        assert "value_map" not in by_addr["LD0/XCBR1.OpCnt.stVal"]

    def test_skip_reasons(self, ied1):
        doc, ied = ied1
        report = build_report(doc, ied)
        assert report["ied"] == "IED1"
        assert report["imported"] == len(ied.points) == 29
        assert len(report["skipped"]) == report["total_skipped"] == 3
        assert report["skip_reasons"] == {
            "missing LNodeType 'MISSING_TYPE'": 1,
            "unsupported bType 'Octet99'": 1,
            "recursive DOType 'LOOP_DO'": 1,
        }
        assert report["details"][0]["logical_devices"] == ["LD0", "LD1"]

    def test_document_report(self):
        doc = parse_scl(SAMPLE_SCL)
        report = build_report(doc)
        assert report["ieds"] == ["IED1", "IED2"]
        assert report["total_imported"] == 31
        assert report["total_skipped"] == 3
        assert len(report["details"]) == 2
        assert report["details"][1]["skip_reasons"] == {}

    def test_template_validates_as_device_config(self, tpl1):
        dev = DeviceConfig(
            id="dev1",
            name="IED1",
            protocol=tpl1["protocol"],
            template_id=tpl1["id"],
            points=[PointConfig(**p) for p in tpl1["points"]],
            protocol_config=tpl1["protocol_config"],
        )
        assert len(dev.points) == 29
        assert dev.protocol_config["ied_name"] == "IED1"

    def test_scl_to_template_selects_ied(self):
        tpl2, report = scl_to_template(SAMPLE_SCL, ied_name="IED2")
        assert tpl2["id"] == "iec61850-scl-ied2"
        assert tpl2["protocol_config"] == {"ied_name": "IED2"}
        assert len(tpl2["points"]) == 2
        assert report["imported"] == 2
        assert report["details"][0]["manufacturer"] == "OtherCo"

        tpl_default, _ = scl_to_template(SAMPLE_SCL)
        assert tpl_default["id"] == "iec61850-scl-ied1"

    def test_scl_to_template_errors(self):
        with pytest.raises(SCLParseError, match="IED 'NOPE' not found"):
            scl_to_template(SAMPLE_SCL, ied_name="NOPE")
        with pytest.raises(SCLParseError, match="contains no <IED>"):
            scl_to_template("<SCL><DataTypeTemplates/></SCL>")


# ---------------------------------------------------------------------------
#  bType 映射表
# ---------------------------------------------------------------------------


class TestBTypeMapping:
    @pytest.mark.parametrize(
        ("btype", "type_id", "expected"),
        [
            ("BOOLEAN", "", "bool"),
            ("INT8", "", "int16"),
            ("INT16", "", "int16"),
            ("INT8U", "", "uint16"),
            ("INT16U", "", "uint16"),
            ("INT24", "", "int32"),
            ("INT32", "", "int32"),
            ("INT24U", "", "uint32"),
            ("INT32U", "", "uint32"),
            ("FLOAT32", "", "float32"),
            ("FLOAT64", "", "float64"),
            ("Enum", "E1", "int16"),
            ("Dbpos", "", "int16"),
            ("Tcmd", "", "int16"),
            ("Quality", "", "uint16"),
            ("Timestamp", "", "string"),
            ("EntryTime", "", "string"),
            ("VisString64", "", "string"),
            ("Unicode255", "", "string"),
            ("ObjRef", "", "string"),
        ],
    )
    def test_btype_mapping(self, btype, type_id, expected):
        extra = ('<EnumType id="E1"><EnumVal ord="0" value="off"/>'
                 '<EnumVal ord="1" value="on"/></EnumType>') if type_id else ""
        doc = parse_scl(_mini_scl(btype=btype, type_id=type_id, extra_templates=extra))
        point = doc.ieds[0].points[0]
        assert point["data_type"] == expected

    def test_unsupported_btype_records_reason(self):
        doc = parse_scl(_mini_scl(btype="Octet99"))
        ied = doc.ieds[0]
        assert ied.points == []
        assert ied.skipped == [{"address": "Ind.stVal",
                                "reason": "unsupported bType 'Octet99'"}]

    def test_fc_controls_access(self):
        cases = {
            "ST": "r", "MX": "r", "CF": "r", "DC": "r",
            "CO": "rw", "SP": "rw", "SV": "rw", "SE": "rw", "SG": "rw",
            "ZZ": "r",
        }
        for fc, expected in cases.items():
            doc = parse_scl(_mini_scl(btype="INT16", fc=fc))
            assert doc.ieds[0].points[0]["access"] == expected, fc

    def test_mx_numeric_is_random_walk_but_string_is_fixed(self):
        doc = parse_scl(_mini_scl(btype="FLOAT32", fc="MX"))
        assert doc.ieds[0].points[0]["generator_type"] == "random_walk"
        doc = parse_scl(_mini_scl(btype="VisString255", fc="MX"))
        assert doc.ieds[0].points[0]["generator_type"] == "fixed"


# ---------------------------------------------------------------------------
#  CLI
# ---------------------------------------------------------------------------


def _cli_args(path: str = "", output: str = "", ied: str = "", batch_dir: str = "",
              list_: bool = False, report: str = "") -> SimpleNamespace:
    return SimpleNamespace(
        scl_command="import", input=path, output=output, ied=ied,
        batch_dir=batch_dir, list=list_, report=report,
    )


class TestSCLCLI:
    def test_import_stdout_keeps_json_clean(self, tmp_path, capsys):
        from protoforge.cli import _scl_command

        src = tmp_path / "sample.icd"
        src.write_text(SAMPLE_SCL, encoding="utf-8")
        _scl_command(_cli_args(path=str(src), ied="IED2"))

        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert data["id"] == "iec61850-scl-ied2"
        assert len(data["points"]) == 2
        # 摘要写到 stderr，不污染 stdout JSON
        assert "IED2: 2 point(s) imported" in captured.err

    def test_import_to_file_and_report(self, tmp_path, capsys):
        from protoforge.cli import _scl_command

        src = tmp_path / "sample.icd"
        src.write_text(SAMPLE_SCL, encoding="utf-8")
        out = tmp_path / "out" / "ied1.json"
        rep = tmp_path / "report.json"
        _scl_command(_cli_args(path=str(src), output=str(out), ied="IED1",
                               report=str(rep)))

        captured = capsys.readouterr()
        assert "IED1: 29 point(s) imported, 3 skipped" in captured.out
        assert "missing LNodeType 'MISSING_TYPE'" in captured.out
        tpl = json.loads(out.read_text(encoding="utf-8"))
        assert tpl["id"] == "iec61850-scl-ied1"
        assert len(tpl["points"]) == 29

        report = json.loads(rep.read_text(encoding="utf-8"))
        assert report["ied"] == "IED1"
        assert report["skip_reasons"]["unsupported bType 'Octet99'"] == 1

    def test_list_ieds(self, tmp_path, capsys):
        from protoforge.cli import _scl_command

        src = tmp_path / "sample.icd"
        src.write_text(SAMPLE_SCL, encoding="utf-8")
        _scl_command(_cli_args(path=str(src), list_=True))
        out = capsys.readouterr().out
        assert "2 IED(s)" in out
        assert "IED1: 29 point(s), 3 skipped, LDs=LD0,LD1, LNs=7" in out
        assert "IED2: 2 point(s), 0 skipped, LDs=MU01, LNs=1" in out

    def test_multi_ied_requires_directory_or_selection(self, tmp_path, capsys):
        from protoforge.cli import _scl_command

        src = tmp_path / "sample.icd"
        src.write_text(SAMPLE_SCL, encoding="utf-8")
        _scl_command(_cli_args(path=str(src), output=str(tmp_path / "x.json")))
        assert "multiple IEDs found" in capsys.readouterr().out

        out_dir = tmp_path / "templates"
        _scl_command(_cli_args(path=str(src), output=str(out_dir)))
        out = capsys.readouterr().out
        assert "2 IED template(s) written" in out
        assert (out_dir / "iec61850-scl-ied1.json").exists()
        assert (out_dir / "iec61850-scl-ied2.json").exists()

    def test_unknown_ied_and_missing_args(self, tmp_path, capsys):
        from protoforge.cli import _scl_command

        src = tmp_path / "sample.icd"
        src.write_text(SAMPLE_SCL, encoding="utf-8")
        _scl_command(_cli_args(path=str(src), ied="NOPE"))
        assert "IED 'NOPE' not found" in capsys.readouterr().out

        _scl_command(_cli_args())
        assert "provide either INPUT or --batch-dir" in capsys.readouterr().out

    def test_batch_dir_skips_bad_and_writes_report(self, tmp_path, capsys):
        from protoforge.cli import _scl_command

        src = tmp_path / "scl"
        (src / "sub").mkdir(parents=True)
        (src / "a.icd").write_text(SAMPLE_SCL, encoding="utf-8")
        (src / "sub" / "b.cid").write_text(_mini_scl(ied_name="ONLY"), encoding="utf-8")
        (src / "bad.scd").write_text("<not-xml", encoding="utf-8")
        (src / "ignore.txt").write_text("not scl", encoding="utf-8")

        out_dir = tmp_path / "templates"
        rep = tmp_path / "batch-report.json"
        _scl_command(_cli_args(batch_dir=str(src), output=str(out_dir), report=str(rep)))

        out = capsys.readouterr().out
        assert "bad.scd" in out and "invalid XML" in out
        assert "2/3 files parsed" in out
        assert "3 template(s) written" in out
        assert (out_dir / "iec61850-scl-ied1.json").exists()
        assert (out_dir / "iec61850-scl-ied2.json").exists()
        assert (out_dir / "sub" / "iec61850-scl-only.json").exists()
        report = json.loads(rep.read_text(encoding="utf-8"))
        assert len(report["reports"]) == 3

    def test_batch_dir_empty_and_missing(self, tmp_path, capsys):
        from protoforge.cli import _scl_command

        _scl_command(_cli_args(batch_dir=str(tmp_path / "missing")))
        assert "batch directory not found" in capsys.readouterr().out

        empty = tmp_path / "empty"
        empty.mkdir()
        _scl_command(_cli_args(batch_dir=str(empty)))
        assert "no SCL files" in capsys.readouterr().out

    def test_usage_without_subcommand(self, capsys):
        from protoforge.cli import _scl_command

        _scl_command(SimpleNamespace(scl_command=None, input="", output="",
                                     ied="", batch_dir="", list=False, report=""))
        assert "usage: protoforge scl import" in capsys.readouterr().out

    def test_import_from_stdin(self, monkeypatch, capsys):
        from io import BytesIO

        from protoforge.cli import _scl_command

        class _Stdin:
            buffer = BytesIO(SAMPLE_SCL.encode("utf-8"))

        monkeypatch.setattr("sys.stdin", _Stdin())
        _scl_command(_cli_args(path="-", ied="IED2"))
        out = capsys.readouterr().out
        assert json.loads(out)["id"] == "iec61850-scl-ied2"


# ---------------------------------------------------------------------------
#  REST API：POST /api/v1/templates/import-scl
# ---------------------------------------------------------------------------


class TestSCLAPI:
    @pytest.mark.asyncio
    async def test_import_selected_ied(self, client):
        resp = await client.post("/api/v1/templates/import-scl", json={
            "scl": SAMPLE_SCL, "ied": "ied2", "filename": "sample.icd",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["template"]["id"] == "iec61850-scl-ied2"
        assert data["template"]["protocol"] == "iec61850"
        assert len(data["template"]["points"]) == 2
        assert data["report"]["ied"] == "IED2"
        assert data["report"]["imported"] == 2

        loaded = await client.get("/api/v1/templates/iec61850-scl-ied2")
        assert loaded.status_code == 200
        assert loaded.json()["protocol_config"] == {"ied_name": "IED2"}

    @pytest.mark.asyncio
    async def test_import_single_ied_without_selection(self, client):
        resp = await client.post("/api/v1/templates/import-scl", json={
            "scl": _mini_scl(ied_name="API1"),
        })
        assert resp.status_code == 200
        assert resp.json()["template"]["id"] == "iec61850-scl-api1"

    @pytest.mark.asyncio
    async def test_inspect_scl_preview(self, client):
        resp = await client.post("/api/v1/templates/inspect-scl", json={
            "scl": SAMPLE_SCL, "filename": "sample.icd",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["source"] == "sample.icd"
        assert data["header"]["id"] == "PF-TEST"
        ieds = {item["name"]: item for item in data["ieds"]}
        assert ieds["IED1"]["points"] == 29
        assert ieds["IED1"]["skipped"] == 3
        assert ieds["IED1"]["logical_devices"] == ["LD0", "LD1"]
        assert ieds["IED1"]["skip_reasons"]["missing LNodeType 'MISSING_TYPE'"] == 1
        assert len(ieds["IED1"]["preview_points"]) == 29
        assert ieds["IED1"]["preview_truncated"] is False
        assert ieds["IED2"]["manufacturer"] == "OtherCo"
        assert ieds["IED2"]["points"] == 2

    @pytest.mark.asyncio
    async def test_inspect_errors(self, client):
        resp = await client.post("/api/v1/templates/inspect-scl",
                                 json={"scl": "<not-xml"})
        assert resp.status_code == 400
        assert "invalid XML" in resp.json()["detail"]

        resp = await client.post("/api/v1/templates/inspect-scl",
                                 json={"scl": "<SCL><DataTypeTemplates/></SCL>"})
        assert resp.status_code == 400
        assert "contains no <IED>" in resp.json()["detail"]

    @pytest.mark.asyncio
    async def test_web_import_instantiate_device_flow(self, client):
        # Web 向导闭环：inspect 预览 → import-scl 生成模板 → instantiate → 创建设备
        preview = await client.post("/api/v1/templates/inspect-scl",
                                    json={"scl": SAMPLE_SCL})
        assert preview.status_code == 200
        assert {i["name"] for i in preview.json()["ieds"]} == {"IED1", "IED2"}

        imported = await client.post("/api/v1/templates/import-scl", json={
            "scl": SAMPLE_SCL, "ied": "IED2", "filename": "sample.icd",
        })
        assert imported.status_code == 200
        template_id = imported.json()["template"]["id"]

        instantiated = await client.post(
            f"/api/v1/templates/{template_id}/instantiate",
            params={"device_id": "scl-web-dev", "device_name": "SCL Web Device"},
        )
        assert instantiated.status_code == 200
        device_config = instantiated.json()
        assert device_config["protocol"] == "iec61850"
        assert len(device_config["points"]) == 2

        created = await client.post("/api/v1/devices", json=device_config)
        assert created.status_code in (200, 201)
        config = await client.get("/api/v1/devices/scl-web-dev/config")
        assert config.status_code == 200
        assert config.json()["protocol"] == "iec61850"
        assert len(config.json()["points"]) == 2

    @pytest.mark.asyncio
    async def test_import_errors(self, client):
        resp = await client.post("/api/v1/templates/import-scl",
                                 json={"scl": "<not-xml"})
        assert resp.status_code == 400
        assert "invalid XML" in resp.json()["detail"]

        resp = await client.post("/api/v1/templates/import-scl",
                                 json={"scl": SAMPLE_SCL})
        assert resp.status_code == 400
        assert "multiple IEDs found" in resp.json()["detail"]

        resp = await client.post("/api/v1/templates/import-scl",
                                 json={"scl": SAMPLE_SCL, "ied": "NOPE"})
        assert resp.status_code == 400
        assert "IED 'NOPE' not found" in resp.json()["detail"]

        resp = await client.post("/api/v1/templates/import-scl",
                                 json={"scl": "<SCL><DataTypeTemplates/></SCL>"})
        assert resp.status_code == 400
        assert "contains no <IED>" in resp.json()["detail"]


# ---------------------------------------------------------------------------
#  与现有 IEC 61850 MMS 从站联调
# ---------------------------------------------------------------------------


def _ber_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    return bytes([0x82, (n >> 8) & 0xFF, n & 0xFF])


def _visible_string(text: str) -> bytes:
    raw = text.encode("ascii")
    return b"\x1a" + _ber_len(len(raw)) + raw


def _read_pdu(address: str) -> bytes:
    content = _visible_string(address)
    return b"\xa4" + _ber_len(len(content)) + content


def _write_pdu(address: str, value: bytes) -> bytes:
    content = _visible_string(address) + value
    return b"\xa6" + _ber_len(len(content)) + content


class TestServerIntegration:
    @pytest.mark.asyncio
    async def test_scl_template_points_reachable_over_mms(self):
        from protoforge.protocols.iec61850.server import (
            IEC61850DeviceBehavior,
            IEC61850Server,
        )

        doc = parse_scl(SAMPLE_SCL)
        tpl = ied_to_template(doc.get_ied("IED1"), doc)
        config = DeviceConfig(
            id="ied1",
            name="IED1",
            protocol="iec61850",
            template_id=tpl["id"],
            points=[PointConfig(**p) for p in tpl["points"]],
            protocol_config=tpl["protocol_config"],
        )

        server = IEC61850Server()
        await server.create_device(config)
        behavior = server._behaviors["ied1"]
        assert isinstance(behavior, IEC61850DeviceBehavior)
        assert len(behavior.get_all_da_paths()) == 29
        assert behavior.get_point_by_da("LD0/MMXU1.PhV.phsA.cVal.mag.f") is not None
        assert behavior.get_point_by_da("LD1/MMXU1.A.cVal.mag.f") is not None

        # GetNameList 返回所有 SCL 展开出的地址
        names_resp = server._process_mms_pdu(b"\xa1\x00")
        assert names_resp is not None and names_resp[0] == 0xA2
        assert b"LD0/MMXU1.PhV.phsA.cVal.mag.f" in names_resp
        assert b"LD1/MMXU1.A.cVal.mag.f" in names_resp

        # MMS Read：测量值（float32/MV）
        read_resp = server._process_mms_pdu(_read_pdu("LD0/MMXU1.PhV.phsA.cVal.mag.f"))
        assert read_resp is not None and read_resp[0] == 0xAD

        # MMS Read：控制量布尔值
        read_bool = server._process_mms_pdu(_read_pdu("LD0/GGIO1.SPCSO.stVal"))
        assert read_bool is not None and read_bool[0] == 0xAD
        assert b"\x01\x01" in read_bool

        # MMS Write：写控制量并回读
        write_resp = server._process_mms_pdu(
            _write_pdu("LD0/GGIO1.SPCSO.stVal", b"\x01\x01\xff")
        )
        assert write_resp == bytes([0xA7, 0x01, 0x00])
        assert behavior.get_value("ld0_ggio1_spcso_stval") is True

        # 未知地址返回服务错误
        err = server._process_mms_pdu(_read_pdu("LD0/NOPE.DO.DA"))
        assert err is not None and err[0] == 0x8D

    def test_template_loads_through_template_manager(self, tmp_path):
        from protoforge.engine.template import TemplateManager

        doc = parse_scl(SAMPLE_SCL, source_name="sample.icd")
        tpl = ied_to_template(doc.get_ied("IED2"), doc)
        (tmp_path / "scl").mkdir()
        (tmp_path / "scl" / "ied2.json").write_text(
            json.dumps(tpl, ensure_ascii=False), encoding="utf-8"
        )

        tm = TemplateManager()
        assert tm.load_extra_dir(tmp_path) == 1
        loaded = tm.get_template("iec61850-scl-ied2")
        assert loaded.protocol == "iec61850"
        assert len(loaded.points) == 2
        assert loaded.points[0].address.startswith("MU01/GGIO1.")
