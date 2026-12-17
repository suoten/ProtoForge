<template>
  <div class="diagnosis-page">
    <h1>{{ t('diagnosis.title') }}</h1>
    <p class="sub">{{ t('diagnosis.subtitle') }}</p>

    <n-card size="small" class="input-card">
      <n-tabs type="segment" v-model:value="mode" size="small">
        <n-tab name="hex">{{ t('diagnosis.tabHex') }}</n-tab>
        <n-tab name="pcap">{{ t('diagnosis.tabPcap') }}</n-tab>
      </n-tabs>

      <div class="form-row" v-if="mode === 'hex'">
        <div class="form-col protocol-col">
          <div class="field-label">{{ t('diagnosis.protocol') }}</div>
          <n-select v-model:value="protocol" :options="protocolOptions" size="small" />
        </div>
        <div class="form-col sample-col">
          <div class="field-label">{{ t('diagnosis.sample') }}</div>
          <n-button size="small" @click="fillSample('ok')">{{ t('diagnosis.sampleOk') }}</n-button>
          <n-button size="small" @click="fillSample('badCrc')">{{ t('diagnosis.sampleBadCrc') }}</n-button>
        </div>
      </div>

      <n-input
        v-if="mode === 'hex'"
        v-model:value="hexText"
        type="textarea"
        :placeholder="t('diagnosis.hexPlaceholder')"
        :autosize="{ minRows: 5, maxRows: 12 }"
        class="mono"
      />

      <div v-if="mode === 'pcap'" class="pcap-zone">
        <n-upload
          :custom-request="uploadPcap"
          accept=".pcap,.cap"
          :max="1"
        >
          <n-upload-dragger>
            <div class="dragger-text">{{ t('diagnosis.pcapDrag') }}</div>
            <div class="dragger-hint">{{ t('diagnosis.pcapHint') }}</div>
          </n-upload-dragger>
        </n-upload>
      </div>

      <div class="actions">
        <n-button type="primary" :loading="loading" @click="runDiagnosis" :disabled="mode === 'hex' && !hexText.trim()">
          🔍 {{ t('diagnosis.run') }}
        </n-button>
        <span class="privacy">{{ t('diagnosis.privacy') }}</span>
      </div>
    </n-card>

    <!-- 疑似死因 -->
    <template v-if="result">
      <h2 class="section-title">{{ t('diagnosis.suspicions') }}
        <n-tag size="small" :type="result.suspicions.length ? 'warning' : 'success'">
          {{ result.suspicions.length || t('diagnosis.none') }}
        </n-tag>
      </h2>
      <n-alert v-for="s in result.suspicions" :key="s.code" type="warning" class="suspicion">
        <b>{{ localized(s.title) }}</b>
        <div class="suspicion-detail">{{ localized(s.detail) }}</div>
        <div class="suspicion-frames" v-if="s.frames && s.frames.length">{{ t('diagnosis.framesLabel') }} #{{ s.frames.join(', #') }}</div>
      </n-alert>

      <!-- 逐帧解析 -->
      <h2 class="section-title">{{ t('diagnosis.frames') }}
        <n-tag size="small">{{ result.total_frames }}</n-tag>
        <n-tag v-if="result.truncated" size="small" type="warning">{{ t('diagnosis.truncated') }}</n-tag>
      </h2>
      <n-card v-for="frame in result.frames" :key="frame.frame_index" size="small" class="frame-card">
        <template #header>
          <span class="frame-idx">#{{ frame.frame_index }}</span>
          <n-tag size="small" type="info">{{ frame.protocol }}</n-tag>
          <span class="frame-summary">{{ frame.summary }}</span>
        </template>
        <div class="frame-hex mono">{{ frame.hex }}</div>
        <n-table v-if="flatFields(frame).length" size="small" :bordered="false" :single-line="false" class="fields-table">
          <thead>
            <tr>
              <th style="width:32%">{{ t('diagnosis.fieldName') }}</th>
              <th style="width:10%">{{ t('diagnosis.fieldOffset') }}</th>
              <th style="width:8%">{{ t('diagnosis.fieldLen') }}</th>
              <th style="width:20%">{{ t('diagnosis.fieldRaw') }}</th>
              <th>{{ t('diagnosis.fieldValue') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, i) in flatFields(frame)" :key="i">
              <td>
                <span :style="{ paddingLeft: row.depth * 18 + 'px' }">
                  <span v-if="row.depth > 0" class="tree-branch">└ </span>{{ row.name }}
                </span>
              </td>
              <td class="mono">{{ row.offset }}</td>
              <td class="mono">{{ row.length }}</td>
              <td class="mono">{{ row.raw }}</td>
              <td>
                {{ row.value }}
                <span v-if="row.note" class="field-note">{{ row.note }}</span>
              </td>
            </tr>
          </tbody>
        </n-table>
        <n-alert v-for="(err, i) in frame.errors" :key="'e' + i" type="error" :bordered="false" class="frame-error">
          ⚠ {{ err }}
        </n-alert>
      </n-card>

      <!-- 行动 CTA：48h 商业救火 -->
      <n-card size="small" class="cta-card">
        <p class="cta-title">{{ t('diagnosis.ctaTitle') }}</p>
        <p class="cta-desc">{{ t('diagnosis.ctaDesc') }}</p>
        <p class="cta-price">{{ t('diagnosis.ctaPrice') }} · {{ t('diagnosis.ctaPromise') }}</p>
        <div class="cta-actions">
          <n-button type="primary" tag="a" href="mailto:suoten@163.com?subject=Rescue" target="_blank" rel="noopener">
            {{ t('diagnosis.ctaMail') }}
          </n-button>
          <n-button tag="a" href="https://ifdian.net/a/protoforge" target="_blank" rel="noopener">
            {{ t('diagnosis.ctaBuy') }}
          </n-button>
        </div>
      </n-card>
    </template>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import {
  NCard, NTag, NButton, NSelect, NInput, NAlert, NTable, NTabs, NTab,
  NUpload, NUploadDragger, useMessage,
} from 'naive-ui'
import { useI18n } from '../i18n.js'
import api from '../api.js'

const { t, locale } = useI18n()
const message = useMessage()

const mode = ref('hex')
const protocol = ref('auto')
const hexText = ref('')
const loading = ref(false)
const result = ref(null)

const protocolOptions = computed(() => [
  { label: t('diagnosis.autoDetect'), value: 'auto' },
  ...['modbus_tcp', 'modbus_rtu', 's7', 'iec104', 'dlt645', 'cjt188', 'fins', 'mc', 'mewtocol']
    .map(p => ({ label: p, value: p })),
])

const SAMPLES = {
  ok: '54 1D 00 00 00 06 01 03 00 00 00 0A',
  badCrc: '01 03 00 00 00 0A 00 00',
}

function fillSample(kind) {
  protocol.value = kind === 'ok' ? 'auto' : 'modbus_rtu'
  hexText.value = SAMPLES[kind]
}

function localized(obj) {
  if (!obj) return ''
  return obj[locale.value === 'en' ? 'en' : 'zh'] || obj.zh || obj.en || ''
}

function flatFields(frame) {
  const rows = []
  const walk = (fields, depth) => {
    for (const f of fields || []) {
      rows.push({ ...f, depth })
      walk(f.children, depth + 1)
    }
  }
  walk(frame.fields, 0)
  return rows
}

async function runDiagnosis() {
  loading.value = true
  result.value = null
  try {
    result.value = await api.diagnoseFrame({
      protocol: protocol.value,
      hex: hexText.value,
    })
  } catch (e) {
    message.error(e?.response?.data?.detail || e?.message || t('diagnosis.failed'))
  } finally {
    loading.value = false
  }
}

async function uploadPcap({ file, onFinish, onError }) {
  loading.value = true
  result.value = null
  try {
    const form = new FormData()
    form.append('file', file.file)
    result.value = await api.diagnosePcap(form)
    mode.value = 'hex'
    onFinish()
  } catch (e) {
    message.error(e?.response?.data?.detail || e?.message || t('diagnosis.failed'))
    onError()
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.diagnosis-page {
  max-width: 1000px;
  margin: 0 auto;
  padding: 24px 16px 40px;
}
.diagnosis-page h1 {
  font-size: 24px;
  margin: 0 0 8px;
}
.sub {
  color: #64748b;
  margin: 0 0 16px;
}
.form-row {
  display: flex;
  gap: 16px;
  margin-top: 12px;
}
.form-col.protocol-col {
  flex: 1;
  max-width: 260px;
}
.form-col.sample-col {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding-bottom: 2px;
}
.field-label {
  font-size: 12px;
  color: #64748b;
  margin-bottom: 4px;
}
.mono {
  font-family: Consolas, Monaco, 'Courier New', monospace;
}
.actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 12px;
}
.privacy {
  font-size: 12px;
  color: #64748b;
}
.pcap-zone {
  margin-top: 12px;
}
.dragger-text {
  font-size: 14px;
  font-weight: 600;
}
.dragger-hint {
  font-size: 12px;
  color: #64748b;
  margin-top: 4px;
}
.section-title {
  font-size: 16px;
  margin: 20px 0 8px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.suspicion {
  margin-bottom: 8px;
}
.suspicion-detail {
  font-size: 13px;
  line-height: 1.7;
  margin-top: 4px;
}
.suspicion-frames {
  font-size: 12px;
  opacity: 0.7;
  margin-top: 4px;
}
.frame-card {
  margin-bottom: 12px;
}
.frame-idx {
  margin-right: 8px;
  font-family: Consolas, monospace;
}
.frame-summary {
  margin-left: 8px;
  font-size: 13px;
  opacity: 0.85;
}
.frame-hex {
  font-size: 12px;
  background: rgba(100, 116, 139, 0.08);
  border-radius: 6px;
  padding: 8px 10px;
  word-break: break-all;
  line-height: 1.6;
  margin-bottom: 10px;
}
.fields-table {
  font-size: 12px;
}
.tree-branch {
  opacity: 0.5;
}
.field-note {
  display: block;
  font-size: 11px;
  color: #64748b;
}
.frame-error {
  margin-top: 8px;
  font-size: 12px;
}
.cta-card {
  margin-top: 20px;
  border: 1px solid #f59e0b;
}
.cta-title {
  font-size: 16px;
  font-weight: 700;
  margin: 0 0 6px;
}
.cta-desc {
  font-size: 13px;
  line-height: 1.7;
  margin: 0 0 6px;
}
.cta-price {
  font-size: 13px;
  font-weight: 600;
  color: #d97706;
  margin: 0 0 10px;
}
.cta-actions {
  display: flex;
  gap: 12px;
}
</style>
