/**
 * IEC 61850 SCL/ICD import — real browser E2E.
 *
 * Covers the full Web closed loop:
 *   Templates page → "Import SCL/ICD" → paste/upload SCL → parse preview
 *   → switch IED / inspect skip reasons & point preview → import as template
 *   → auto-open instantiate modal → create device → navigate to Devices page.
 *
 * Requires a running ProtoForge server with PROTOFORGE_ADMIN_PASSWORD=admin
 * (or E2E_USERNAME / E2E_PASSWORD overriding the defaults).
 */

import { test, expect } from '@playwright/test';

const BASE = (process.env.BASE_URL || 'http://localhost:8000').replace(/\/$/, '');
const API = `${BASE}/api/v1`;
const USERNAME = process.env.E2E_USERNAME || 'admin';
const PASSWORD = process.env.E2E_PASSWORD || 'admin';

function buildScl(prefix) {
  const iedA = `PFA_${prefix}`;
  const iedB = `PFB_${prefix}`;
  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<SCL xmlns="http://www.iec.ch/61850/2003/SCL" version="2007" revision="B">
  <Header id="PF-E2E" version="1" revision="1" toolID="ProtoForgeE2E"/>
  <IED name="${iedA}" desc="E2E Feeder Protection" manufacturer="ProtoForge" type="PF-100" configVersion="1.0">
    <AccessPoint name="AP1">
      <Server>
        <LDevice inst="LD0" desc="Protection">
          <LN0 lnClass="LLN0" inst="" lnType="LLN0_TYPE">
            <DOI name="Mod"><DAI name="stVal" desc="Mode"/></DOI>
          </LN0>
          <LN lnClass="MMXU" inst="1" lnType="MMXU_TYPE">
            <DOI name="PhV">
              <SDI name="units"><DAI name="SIUnit"><Val>V</Val></DAI></SDI>
              <SDI name="phsA">
                <SDI name="cVal"><SDI name="mag"><DAI name="f" desc="Phase A voltage"/></SDI></SDI>
              </SDI>
            </DOI>
          </LN>
          <LN lnClass="XCBR" inst="1" lnType="XCBR_TYPE"/>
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
  <IED name="${iedB}" desc="E2E Merging Unit" manufacturer="OtherCo" type="MU-200" configVersion="2.1">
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
</SCL>`;
  return { xml, iedA, iedB };
}

function uniqueSuffix() {
  return `${Date.now().toString(36)}${Math.floor(Math.random() * 10000)
    .toString(36)
    .padStart(3, '0')}`;
}

async function login(page) {
  await page.goto(`${BASE}/`);
  const loginInput = page.locator('input[placeholder*="用户名"], input[placeholder*="Username"]');
  if (await loginInput.isVisible({ timeout: 3000 }).catch(() => false)) {
    await loginInput.fill(USERNAME);
    await page.locator('input[type="password"]').first().fill(PASSWORD);
    await page.locator('button:has-text("登"), button:has-text("Login")').first().click();
  }
  await expect(page.locator('.n-layout-sider')).toBeVisible({ timeout: 15000 });
}

async function apiToken(request) {
  const res = await request.post(`${API}/auth/login`, {
    data: { username: USERNAME, password: PASSWORD },
  });
  expect(res.ok(), `API login failed: ${res.status()}`).toBeTruthy();
  return (await res.json()).access_token;
}

function modalWithTitle(page, titlePattern) {
  return page
    .locator('.n-modal')
    .filter({ has: page.locator('.n-card-header__main', { hasText: titlePattern }) });
}

async function selectIed(page, modal, iedName) {
  await modal.locator('.n-base-selection').click();
  const option = page.locator('.n-base-select-option').filter({ hasText: iedName });
  await expect(option).toBeVisible();
  await option.click();
}

test.describe('IEC 61850 SCL/ICD Import E2E', () => {
  test('paste SCL → preview → switch IED → import → instantiate → device list', async ({ page, request }) => {
    test.setTimeout(120_000);

    const suffix = uniqueSuffix();
    const { xml, iedA, iedB } = buildScl(suffix);
    const deviceId = `e2e-scl-${suffix}`;
    const deviceName = `SCL E2E ${suffix}`;
    let token = null;
    let templateId = null;

    try {
      token = await apiToken(request);
      await login(page);

      await page.goto(`${BASE}/templates`);
      const importEntry = page.getByRole('button', { name: /导入 SCL\/ICD|Import SCL\/ICD/ });
      await expect(importEntry).toBeVisible({ timeout: 15000 });
      await importEntry.click();

      const sclModal = modalWithTitle(page, /IEC 61850 SCL\/ICD/);
      await expect(sclModal).toBeVisible();

      // Paste SCL and parse preview
      await sclModal.locator('textarea').fill(xml);
      const [inspectResp] = await Promise.all([
        page.waitForResponse(
          (r) => r.url().includes('/api/v1/templates/inspect-scl') && r.request().method() === 'POST',
        ),
        sclModal.getByRole('button', { name: /解析预览|Parse & Preview/ }).click(),
      ]);
      expect(inspectResp.status()).toBe(200);
      const inspection = await inspectResp.json();
      expect(inspection.ieds.map((i) => i.name)).toEqual([iedA, iedB]);

      // Preview renders IED count, points, skip reasons and point table
      await expect(sclModal.getByText(/2 个 IED|2 IED\(s\)/)).toBeVisible();
      await expect(sclModal.getByText(/跳过原因|Skip reasons/)).toBeVisible();
      await expect(sclModal.getByText(/unsupported bType 'Octet99'/)).toBeVisible();
      await expect(sclModal.getByText('LD0/MMXU1.PhV.phsA.cVal.mag.f', { exact: true })).toBeVisible();
      await expect(
        sclModal.getByRole('button', { name: /导入为模板（29 点）|Import as Template \(29 points\)/ }),
      ).toBeEnabled();

      // Switch to IED B: 2 points, no skipped nodes
      await selectIed(page, sclModal, iedB);
      await expect(sclModal.getByText('OtherCo')).toBeVisible();
      await expect(sclModal.getByText('MU-200')).toBeVisible();
      await expect(sclModal.getByText('MU01/GGIO1.Ind.stVal')).toBeVisible();
      await expect(sclModal.getByText(/跳过原因|Skip reasons/)).toHaveCount(0);
      await expect(
        sclModal.getByRole('button', { name: /导入为模板（2 点）|Import as Template \(2 points\)/ }),
      ).toBeEnabled();

      // Switch back to IED A for import
      await selectIed(page, sclModal, iedA);
      await expect(sclModal.getByText(/跳过原因|Skip reasons/)).toBeVisible();
      await expect(sclModal.getByText('LD0/MMXU1.PhV.phsA.cVal.mag.f', { exact: true })).toBeVisible();

      // Import as template
      const importBtn = sclModal.getByRole('button', { name: /导入为模板|Import as Template/ });
      await expect(importBtn).toBeEnabled();
      const [importResp] = await Promise.all([
        page.waitForResponse(
          (r) => r.url().includes('/api/v1/templates/import-scl') && r.request().method() === 'POST',
        ),
        importBtn.click(),
      ]);
      expect(importResp.status()).toBe(200);
      const importBody = await importResp.json();
      templateId = importBody.template.id;
      expect(templateId).toMatch(/^iec61850-scl-/);
      expect(importBody.template.protocol).toBe('iec61850');
      expect(importBody.template.points).toHaveLength(29);
      expect(importBody.template.points.map((p) => p.address)).toContain(
        'LD0/MMXU1.PhV.phsA.cVal.mag.f',
      );
      await expect(sclModal).toBeHidden();

      // Import closes the loop by auto-opening the instantiate modal
      const instModal = modalWithTitle(page, /从模板实例化设备|Instantiate Device from Template/);
      await expect(instModal).toBeVisible({ timeout: 10000 });
      await instModal
        .locator('.n-form-item')
        .filter({ hasText: /设备ID|Device ID/ })
        .locator('input')
        .fill(deviceId);
      await instModal
        .locator('.n-form-item')
        .filter({ hasText: /设备名称|Device Name/ })
        .locator('input')
        .fill(deviceName);

      const [createResp] = await Promise.all([
        page.waitForResponse(
          (r) => r.url().endsWith('/api/v1/devices') && r.request().method() === 'POST',
        ),
        instModal.getByRole('button', { name: /^(创建设备|Create Device)$/ }).click(),
      ]);
      expect([200, 201]).toContain(createResp.status());
      const created = await createResp.json();
      if (created && typeof created === 'object' && created.id) {
        expect(created.id).toBe(deviceId);
        expect(created.protocol).toBe('iec61850');
      }

      // Lands on Devices page with the new device visible
      await page.waitForURL(/\/devices(\?.*)?$/);
      await expect(page.getByText(deviceId, { exact: true }).first()).toBeVisible({ timeout: 10000 });
      await expect(page.getByText(deviceName, { exact: true }).first()).toBeVisible({ timeout: 10000 });

      // Verify the created device config through the API
      const headers = { Authorization: `Bearer ${token}` };
      const detailResp = await request.get(`${API}/devices/${deviceId}`, { headers });
      expect(detailResp.ok()).toBeTruthy();
      const detail = await detailResp.json();
      expect(detail.protocol).toBe('iec61850');

      const configResp = await request.get(`${API}/devices/${deviceId}/config`, { headers });
      expect(configResp.ok()).toBeTruthy();
      const config = await configResp.json();
      expect(config.protocol).toBe('iec61850');
      expect(config.protocol_config?.ied_name).toBe(iedA);
      expect(config.points).toHaveLength(29);
      expect(config.points.map((p) => p.address)).toContain('LD0/MMXU1.PhV.phsA.cVal.mag.f');

      // Template is listed and persisted
      const tplResp = await request.get(`${API}/templates/${templateId}`, { headers });
      expect(tplResp.ok()).toBeTruthy();
      const tpl = await tplResp.json();
      expect(tpl.protocol).toBe('iec61850');
      expect(tpl.points).toHaveLength(29);
    } finally {
      if (token) {
        const headers = { Authorization: `Bearer ${token}` };
        if (deviceId) {
          await request
            .delete(`${API}/devices/${encodeURIComponent(deviceId)}`, { headers })
            .catch(() => {});
        }
        if (templateId) {
          await request
            .delete(`${API}/templates/${encodeURIComponent(templateId)}`, { headers })
            .catch(() => {});
        }
      }
    }
  });

  test('upload .icd file auto-parses and previews IEDs', async ({ page }) => {
    test.setTimeout(60_000);

    const suffix = uniqueSuffix();
    const { xml, iedA, iedB } = buildScl(suffix);
    const filename = `e2e-${suffix}.icd`;

    await login(page);
    await page.goto(`${BASE}/templates`);

    const importEntry = page.getByRole('button', { name: /导入 SCL\/ICD|Import SCL\/ICD/ });
    await expect(importEntry).toBeVisible({ timeout: 15000 });
    await importEntry.click();

    const sclModal = modalWithTitle(page, /IEC 61850 SCL\/ICD/);
    await expect(sclModal).toBeVisible();

    const [inspectResp] = await Promise.all([
      page.waitForResponse(
        (r) => r.url().includes('/api/v1/templates/inspect-scl') && r.request().method() === 'POST',
      ),
      sclModal.locator('input[type="file"]').setInputFiles({
        name: filename,
        mimeType: 'application/xml',
        buffer: Buffer.from(xml, 'utf8'),
      }),
    ]);
    expect(inspectResp.status()).toBe(200);
    const inspection = await inspectResp.json();
    expect(inspection.ieds.map((i) => i.name)).toEqual([iedA, iedB]);
    expect(inspection.ieds[0].points).toBe(29);
    expect(inspection.ieds[1].points).toBe(2);

    await expect(sclModal.getByText(filename, { exact: true })).toBeVisible();
    await expect(sclModal.getByText(/2 个 IED|2 IED\(s\)/)).toBeVisible();
    await expect(sclModal.getByText(/跳过原因|Skip reasons/)).toBeVisible();
    await expect(sclModal.getByText('LD0/MMXU1.PhV.phsA.cVal.mag.f', { exact: true })).toBeVisible();

    await sclModal.getByRole('button', { name: /取消|Cancel/ }).click();
    await expect(sclModal).toBeHidden();
  });
});
