<template>
  <div>
    <n-space vertical size="large">
      <!-- FIXED(社区反馈 2026-12-24 UX): P1-7 Docker 环境端口映射自检提示（安静提示条） -->
      <n-alert v-if="inContainer" type="info" :bordered="false">{{ t('protocols.dockerPortHint') }}</n-alert>
      <n-space justify="space-between" align="center">
        <div>
          <div class="pf-section-title">{{ t('protocols.title') }}</div>
          <div class="pf-section-desc">{{ t('protocols.subtitle') }}</div>
        </div>
        <n-space>
          <n-button type="primary" @click="startAll" :loading="startingAll" :disabled="startingAll || stoppingAll">
            <template #icon><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3"/></svg></template>
            {{ t('protocols.startAll') }}
          </n-button>
          <n-button type="warning" @click="stopAll" :loading="stoppingAll" :disabled="startingAll || stoppingAll">
            <template #icon><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg></template>
            {{ t('protocols.stopAll') }}
          </n-button>
        </n-space>
      </n-space>

      <n-spin :show="dataLoading">
      <n-grid v-if="!dataLoading || protocols.length > 0" :cols="responsiveCols" :x-gap="16" :y-gap="16">
        <n-gi v-for="p in protocols" :key="p.name">
          <n-card size="small" hoverable>
            <template #header>
              <n-space align="center" size="small">
                <div :style="{ width:'36px',height:'36px',borderRadius:'10px',display:'flex',alignItems:'center',justifyContent:'center',background: protocolColors[p.name] || '#f1f5f9' }">
                  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="white" stroke-width="2"><path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/></svg>
                </div>
                <div>
                  <div style="font-weight:600;font-size:14px">{{ p.display_name || p.name }}</div>
                  <div style="font-size:11px;color:#94a3b8">{{ p.description || t('protocols.defaultDesc') }}</div>
                </div>
              </n-space>
            </template>
            <template #header-extra>
              <n-tag :type="p.status === 'running' ? 'success' : 'default'" size="small" :bordered="false">
                <template #icon v-if="p.status === 'running'">
                  <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg>
                </template>
                {{ p.status === 'running' ? t('common.running') : t('common.stopped') }}
              </n-tag>
            </template>
            <n-space justify="space-between" align="center">
              <n-space size="small" align="center">
                <n-text depth="3" style="font-size:12px">{{ p.status === 'running' && p.effective_port ? t('common.port') + ' ' + p.effective_port : (p.default_port ? t('common.port') + ' ' + p.default_port : '') }}</n-text>
                <n-tooltip trigger="hover">
                  <template #trigger>
                    <n-tag size="tiny" :type="protocolModes[p.name] === 'Broker' || protocolModes[p.name] === 'SIP' || protocolModes[p.name] === 'Agent' ? 'warning' : 'info'" :bordered="false" style="cursor:help">
                      {{ protocolModes[p.name] || 'Server' }}
                    </n-tag>
                  </template>
                  {{ t('protocols.roleHint.' + (protocolModes[p.name] || 'Server')) }}
                </n-tooltip>
              </n-space>
              <n-space size="small">
                <n-button v-if="p.status !== 'running'" type="primary" size="small" :loading="startingProtocol === p.name" @click="quickStart(p.name)">{{ t('protocols.quickStart') }}</n-button>
                <n-button v-else type="warning" size="small" :loading="stoppingProtocol === p.name" @click="stopProtocol(p.name)">{{ t('common.stop') }}</n-button>
                <n-button size="small" tertiary @click="openAdvanced(p)">{{ t('protocols.advancedConfig') }}</n-button>
                <n-button size="small" tertiary @click="runDiagnose(p.name)">{{ t('protocols.diagnose') }}</n-button>
                <n-button size="small" tertiary @click="showProtocolInfo(p.name)">{{ t('common.detail') }}</n-button>
              </n-space>
            </n-space>
          </n-card>
        </n-gi>
      </n-grid>
      <n-grid v-else :cols="responsiveCols" :x-gap="16" :y-gap="16">
        <n-gi v-for="i in 6" :key="i">
          <n-card size="small">
            <n-skeleton text style="width:60%" />
            <n-skeleton text style="width:40%" />
            <n-skeleton text :repeat="2" style="margin-top:12px" />
          </n-card>
        </n-gi>
      </n-grid>
      <EmptyState v-if="protocols.length === 0 && !dataLoading"
        :title="t('protocols.noProtocols')"
        :description="t('protocols.noProtocolsDesc')"
        iconPath="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"
      />
      </n-spin>

      <!-- Advanced Config Modal -->
      <n-modal v-model:show="showAdvanced" preset="card" :title="t('protocols.advancedConfigTitle', { name: advancedProtocol.display_name || advancedProtocol.name })" style="width:min(560px, 90vw)">
        <n-alert type="info" :bordered="false" style="margin-bottom: 12px">{{ t('protocols.advancedConfigHint') }}</n-alert>
        <!-- GB28181 专属配置引导 -->
        <n-alert v-if="advancedProtocol.name === 'gb28181'" type="warning" :bordered="false" style="margin-bottom: 12px" :title="t('protocols.gb28181ConfigTitle')">
          <div style="font-size: 13px; line-height: 1.8">
            <div style="font-weight: 600; margin-bottom: 4px">{{ t('protocols.gb28181ConfigMode') }}</div>
            <div>{{ t('protocols.gb28181ConfigStep1') }}</div>
            <div>{{ t('protocols.gb28181ConfigStep2') }}</div>
            <div>{{ t('protocols.gb28181ConfigStep3') }}</div>
            <div style="margin-top: 4px; color: #d97706">{{ t('protocols.gb28181ConfigWarning') }}</div>
          </div>
        </n-alert>
        <!-- 简化：常用连接项直接展示，其余参数折叠到「高级选项」；留空使用默认值，不再预填过期 schema 默认值 -->
        <n-form :model="advancedConfig" label-placement="left" label-width="150">
          <n-form-item v-for="[key, info] in advancedCoreEntries" :key="key" :label="configFieldLabel(key, info)">
            <n-select v-if="info.enum && info.enum.length" v-model:value="advancedConfig[key]" :options="enumOptions(info)" clearable :placeholder="configFieldPlaceholder(key, info)" style="width:100%" />
            <n-select v-else-if="info.type === 'boolean'" v-model:value="advancedConfig[key]" :options="booleanSelectOptions" clearable :placeholder="configFieldPlaceholder(key, info)" style="width:100%" />
            <n-input-number v-else-if="info.type === 'number' || info.type === 'integer'" v-model:value="advancedConfig[key]" :placeholder="configFieldPlaceholder(key, info)" style="width:100%" />
            <n-input v-else v-model:value="advancedConfig[key]" :placeholder="configFieldPlaceholder(key, info)" />
            <template #feedback v-if="info.description"><n-text depth="3" style="font-size:12px">{{ info.description }}</n-text></template>
          </n-form-item>
          <n-collapse v-if="advancedExtraEntries.length" style="margin-top: 4px">
            <n-collapse-item :title="t('protocols.advancedOptionsCount', { count: advancedExtraEntries.length })" name="advanced-extra">
              <n-form-item v-for="[key, info] in advancedExtraEntries" :key="key" :label="configFieldLabel(key, info)">
                <n-select v-if="info.enum && info.enum.length" v-model:value="advancedConfig[key]" :options="enumOptions(info)" clearable :placeholder="configFieldPlaceholder(key, info)" style="width:100%" />
                <n-select v-else-if="info.type === 'boolean'" v-model:value="advancedConfig[key]" :options="booleanSelectOptions" clearable :placeholder="configFieldPlaceholder(key, info)" style="width:100%" />
                <n-input-number v-else-if="info.type === 'number' || info.type === 'integer'" v-model:value="advancedConfig[key]" :placeholder="configFieldPlaceholder(key, info)" style="width:100%" />
                <n-input v-else v-model:value="advancedConfig[key]" :placeholder="configFieldPlaceholder(key, info)" />
                <template #feedback v-if="info.description"><n-text depth="3" style="font-size:12px">{{ info.description }}</n-text></template>
              </n-form-item>
            </n-collapse-item>
          </n-collapse>
        </n-form>
        <template #action>
          <n-space justify="space-between" style="width:100%">
            <n-button quaternary size="small" @click="resetAdvancedDefaults">{{ t('protocols.resetDefaults') }}</n-button>
            <n-space>
              <n-button @click="showAdvanced = false">{{ t('common.cancel') }}</n-button>
              <n-button type="primary" @click="startWithConfig" :loading="starting">{{ t('common.start') }}</n-button>
            </n-space>
          </n-space>
        </template>
      </n-modal>

      <!-- Protocol Detail Modal -->
      <n-modal v-model:show="showInfoModal" preset="card" :title="t('protocols.protocolDetailTitle', { name: protocolInfoName })" style="width:min(600px, 90vw)">
        <n-spin :show="loadingInfo">
          <n-space vertical v-if="protocolInfoData">
            <n-descriptions label-placement="left" :column="1" bordered size="small">
              <n-descriptions-item :label="t('common.protocolName')">{{ protocolInfoData.name || protocolInfoName }}</n-descriptions-item>
              <n-descriptions-item :label="t('common.displayName')">{{ protocolInfoData.display_name || '-' }}</n-descriptions-item>
              <n-descriptions-item :label="t('common.description')">{{ protocolInfoData.description || '-' }}</n-descriptions-item>
              <n-descriptions-item :label="t('common.defaultPort')">{{ protocolInfoData.default_port || '-' }}</n-descriptions-item>
              <n-descriptions-item :label="t('common.mode')">{{ protocolInfoData.mode || 'Server' }}</n-descriptions-item>
              <n-descriptions-item :label="t('common.version')">{{ protocolInfoData.version || '-' }}</n-descriptions-item>
            </n-descriptions>
            <n-text strong v-if="protocolInfoData.features && protocolInfoData.features.length > 0" style="font-size:13px">{{ t('common.features') }}:</n-text>
            <n-space v-if="protocolInfoData.features && protocolInfoData.features.length > 0" size="small">
              <n-tag v-for="f in protocolInfoData.features" :key="f" size="tiny" type="info" :bordered="false">{{ f }}</n-tag>
            </n-space>
            <n-text strong v-if="protocolConfigData && Object.keys(protocolConfigData).length > 0" style="font-size:13px">{{ t('common.configParams') }}:</n-text>
            <n-data-table v-if="protocolConfigData && Object.keys(protocolConfigData).length > 0"
              :columns="configInfoColumns" :data="configInfoRows" :bordered="false" size="small" />
          </n-space>
        </n-spin>
        <template #action>
          <n-button @click="showInfoModal = false">{{ t('common.close') }}</n-button>
        </template>
      </n-modal>

      <!-- Start Progress Modal -->
      <n-modal v-model:show="showProgressModal" :mask-closable="false" :close-on-esc="false" preset="card"
        :title="progressModalTitle" style="width:min(520px, 90vw)">
        <div style="min-height: 180px">
          <!-- Single protocol start progress -->
          <template v-if="progressMode === 'single-start' || progressMode === 'single-stop'">
            <div style="text-align:center;padding: 16px 0 8px">
              <div style="font-size:15px;font-weight:500;margin-bottom:16px">
                {{ progressMode === 'single-start' ? t('protocols.startingProtocol', { name: progressTarget }) : t('protocols.stoppingProtocol', { name: progressTarget }) }}
              </div>
              <!-- Step indicators -->
              <n-space vertical size="large" style="max-width:320px;margin:0 auto;text-align:left">
                <div v-for="(step, idx) in progressSteps" :key="idx"
                  :style="{ display:'flex', alignItems:'center', gap:'12px', opacity: getStepOpacity(idx), transition: 'all 0.4s ease' }">
                  <div :style="{ width:'28px',height:'28px',borderRadius:'50%',display:'flex',alignItems:'center',justifyContent:'center',fontSize:'13px',fontWeight:600,transition:'all 0.4s ease',background: getStepBg(idx), color: getStepColor(idx) }">
                    <svg v-if="step.status === 'done'" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="3"><polyline points="20 6 9 17 4 12"/></svg>
                    <svg v-else-if="step.status === 'error'" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="3"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                    <n-spin v-else-if="step.status === 'active'" :size="14" />
                    <span v-else>{{ idx + 1 }}</span>
                  </div>
                  <span :style="{ fontSize:'14px', color: step.status === 'pending' ? '#94a3b8' : step.status === 'error' ? '#e88080' : '#334155', fontWeight: step.status === 'active' ? 600 : 400, transition: 'all 0.3s ease' }">{{ step.label }}</span>
                </div>
              </n-space>
              <!-- Error message -->
              <n-alert v-if="progressError" type="error" :bordered="false" style="margin-top:16px;text-align:left">
                {{ progressError }}
              </n-alert>
            </div>
          </template>

          <!-- Batch start/stop progress -->
          <template v-if="progressMode === 'batch-start' || progressMode === 'batch-stop'">
            <div style="margin-bottom:12px">
              <n-progress :percentage="batchPercentage" :show-indicator="true"
                :status="batchHasError ? 'warning' : 'success'"
                :height="8" :border-radius="4" />
              <div style="text-align:center;margin-top:8px;font-size:13px;color:#64748b">
                {{ progressMode === 'batch-start'
                  ? t('protocols.batchProgress', { current: batchCurrent, total: batchTotal })
                  : t('protocols.batchProgress', { current: batchCurrent, total: batchTotal }) }}
              </div>
            </div>
            <div style="max-height:240px;overflow-y:auto">
              <div v-for="item in batchItems" :key="item.name"
                :style="{ padding:'8px 12px', borderRadius:'8px', marginBottom:'4px', background: item.status === 'active' ? '#f0f9ff' : item.status === 'success' ? '#f0fdf4' : item.status === 'error' ? '#fef2f2' : 'transparent', transition: 'all 0.3s ease' }">
                <div style="display:flex;align-items:center;justify-content:space-between">
                  <div style="display:flex;align-items:center;gap:8px">
                    <div :style="{ width:'8px',height:'8px',borderRadius:'50%',background: item.status === 'success' ? '#18a058' : item.status === 'error' ? '#d03050' : item.status === 'active' ? '#2080f0' : '#c0c4cc', transition: 'all 0.3s ease' }">
                      <div v-if="item.status === 'active'" style="width:8px;height:8px;border-radius:50%;background:#2080f0;animation:pulse 1.5s ease-in-out infinite"></div>
                    </div>
                    <span style="font-size:13px;font-weight:500">{{ item.displayName || item.name }}</span>
                  </div>
                  <n-tag :type="item.status === 'success' ? 'success' : item.status === 'error' ? 'error' : item.status === 'active' ? 'info' : 'default'"
                    size="tiny" :bordered="false">
                    {{ item.status === 'success' ? t('protocols.batchItemSuccess')
                      : item.status === 'error' ? t('protocols.batchItemFailed')
                      : item.status === 'active' ? t('protocols.batchItemStarting')
                      : item.status === 'canceled' ? t('protocols.batchItemCanceled')
                      : t('protocols.batchItemPending') }}
                  </n-tag>
                </div>
                <!-- FIXED(UX-02): 失败项展示具体原因（端口冲突/依赖缺失等），不再只显示"失败"标签 -->
                <div v-if="item.status === 'error' && item.detail" style="font-size:12px;color:#d03050;margin:4px 0 0 16px;word-break:break-all">
                  {{ item.detail }}
                </div>
              </div>
            </div>
          </template>
        </div>
        <template #action>
          <n-space justify="space-between" style="width:100%">
            <!-- FIXED(UX-02): 批量启动/停止进行中提供取消入口，已启动的协议保留 -->
            <n-button v-if="!progressDone && (progressMode === 'batch-start' || progressMode === 'batch-stop')"
              size="small" @click="cancelBatch">{{ t('protocols.cancelBatch') }}</n-button>
            <span v-else></span>
            <n-space>
              <n-button v-if="progressDone && progressMode === 'batch-start' && batchHasError"
                size="small" type="warning" @click="retryFailedBatch">{{ t('protocols.retryFailed') }}</n-button>
              <n-button v-if="progressDone" type="primary" @click="closeProgressModal">{{ t('common.close') }}</n-button>
              <n-button v-else-if="progressMode === 'single-start' || progressMode === 'single-stop'" disabled>{{ t('protocols.batchItemStarting') }}</n-button>
            </n-space>
          </n-space>
        </template>
      </n-modal>

      <!-- 连接诊断弹窗（UX：一键体检"连不上"类问题） -->
      <n-modal v-model:show="showDiag" preset="card" :title="t('protocols.diagnosticsTitle', { name: diagProtocol })" style="width:min(560px, 90vw)">
        <n-spin :show="diagLoading">
          <n-space vertical size="small">
            <template v-if="diagResult">
              <n-alert :type="diagResult.ok ? (diagHasWarn ? 'warning' : 'success') : 'error'" :bordered="false">
                {{ diagResult.ok ? (diagHasWarn ? t('protocols.diagAllPassWarn') : t('protocols.diagAllPass')) : t('protocols.diagHasFail') }}
              </n-alert>
              <div v-for="c in diagResult.checks" :key="c.key" style="display:flex;align-items:flex-start;gap:8px;padding:6px 10px;border-radius:6px;background:rgba(128,128,128,0.08)">
                <span :style="{ color: c.warn ? '#f0a020' : (c.ok ? '#18a058' : '#d03050'), fontWeight: 700, minWidth: '14px' }">{{ c.warn ? '⚠' : (c.ok ? '✓' : '✗') }}</span>
                <div>
                  <div style="font-size:13px">{{ t('protocols.diag_' + c.key) }}<n-text depth="3" style="font-size:12px;margin-left:8px">{{ c.detail }}</n-text></div>
                  <n-text v-if="(c.warn || !c.ok) && c.suggestion" type="warning" style="font-size:12px;white-space:pre-wrap">{{ t('protocols.' + c.suggestion) }}</n-text>
                </div>
              </div>
            </template>
            <n-divider style="margin:8px 0" />
            <div style="font-size:13px;font-weight:600">{{ t('protocols.outboundTest') }}</div>
            <n-space size="small">
              <n-input v-model:value="diagOutHost" :placeholder="t('protocols.outboundHost')" style="width:200px" size="small" />
              <n-input-number v-model:value="diagOutPort" size="small" style="width:120px" :placeholder="t('common.port')" />
              <n-button size="small" type="primary" :loading="diagOutLoading" @click="runOutboundTest">{{ t('protocols.outboundTestBtn') }}</n-button>
            </n-space>
            <n-alert v-if="diagOutResult" :type="diagOutResult.ok ? 'success' : 'error'" :bordered="false" size="small">
              {{ diagOutResult.ok ? t('protocols.outboundOk', { ms: diagOutResult.latency_ms }) : t('protocols.outboundFail', { error: diagOutResult.error || '' }) }}
            </n-alert>
          </n-space>
        </n-spin>
        <template #action>
          <n-space justify="space-between" style="width:100%">
            <n-button size="small" @click="runDiagnose(diagProtocol)" :loading="diagLoading">{{ t('protocols.diagRerun') }}</n-button>
            <n-button @click="showDiag = false">{{ t('common.close') }}</n-button>
          </n-space>
        </template>
      </n-modal>
    </n-space>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { NSpace, NGrid, NGi, NCard, NTag, NButton, NAlert, NModal, NForm, NFormItem, NInput, NInputNumber, NText, NDescriptions, NDescriptionsItem, NDataTable, NSpin, NProgress, NSkeleton, NTooltip, NDivider, NCollapse, NCollapseItem, useMessage, useDialog, NSelect } from 'naive-ui'
import api from '../api.js'
import { useI18n } from '../i18n.js'
import { protocolColors, protocolModes } from '../constants.js'
import EmptyState from '../components/EmptyState.vue'
import { useWebSocketPool } from '../composables/useWebSocketPool'

const message = useMessage()
const { t } = useI18n()
const dialog = useDialog()
const protocols = ref([])
const dataLoading = ref(false)
// FIXED(社区反馈 2026-12-24 UX): P1-7 Docker 环境检测（/health.in_container）
const inContainer = ref(false)
const showAdvanced = ref(false)
const starting = ref(false)
const startingProtocol = ref(null)
const stoppingProtocol = ref(null)
const startingAll = ref(false)
const stoppingAll = ref(false)
const advancedProtocol = ref({})
const advancedConfig = ref({})
const advancedDefaults = ref({})
const advancedConfigSchema = computed(() => {
  const schema = advancedProtocol.value.config_schema || {}
  const properties = schema.properties || {}
  return properties
})
// 简化：只有这些关键连接项默认展开，其余参数折叠进「高级选项」。
const CORE_CONFIG_KEYS = new Set([
  'host', 'port', 'endpoint', 'server_host', 'server_port', 'center_host', 'center_port',
  'broker_host', 'broker_port', 'serial_port', 'mode', 'baudrate', 'baud_rate',
])
const advancedConfigEntries = computed(() =>
  Object.entries(advancedConfigSchema.value).filter(([, info]) => info && typeof info === 'object' && info.type)
)
const advancedCoreEntries = computed(() => {
  const core = advancedConfigEntries.value.filter(([key]) => CORE_CONFIG_KEYS.has(key))
  // 少数协议没有通用连接字段（如 IEC 104、IEC 61850）：至少展示前两项，避免弹窗默认空白
  return core.length ? core : advancedConfigEntries.value.slice(0, 2)
})
const advancedExtraEntries = computed(() => {
  const coreKeys = new Set(advancedCoreEntries.value.map(([key]) => key))
  return advancedConfigEntries.value.filter(([key]) => !coreKeys.has(key))
})
function enumOptions(info) {
  return (info.enum || []).map(v => ({ label: String(v), value: v }))
}
function configFieldLabel(key, info) {
  const i18nKey = `protocols.fieldLabels.${key}`
  const translated = t(i18nKey)
  if (translated !== i18nKey) return translated
  if (info?.title) return info.title
  // 兜底：避免直接暴露原始英文 key（如 auth_required → Auth required）
  return key.replace(/_/g, ' ').replace(/^\w/, c => c.toUpperCase())
}
function formatDefaultValue(val) {
  if (val === true) return t('common.true')
  if (val === false) return t('common.false')
  return String(val)
}
function configFieldPlaceholder(key, info) {
  const raw = advancedDefaults.value[key]
  const val = (raw !== undefined && raw !== null && raw !== '') ? raw : info.default
  if (val === undefined || val === null || val === '') return t('protocols.useDefault')
  return t('protocols.defaultPlaceholder', { value: formatDefaultValue(val) })
}
function coerceBoolean(value, fallback) {
  if (value === true || value === 1 || value === '1' || String(value).trim().toLowerCase() === 'true') return true
  if (value === false || value === 0 || value === '0' || String(value).trim().toLowerCase() === 'false') return false
  return fallback
}
function resetAdvancedDefaults() {
  const next = {}
  for (const [key] of advancedConfigEntries.value) next[key] = null
  advancedConfig.value = next
}
// FIXED(用户反馈 v1.6.33): schema 的 boolean 字段（如 ab/fanuc 的 raw_frames）
// 渲染为真开关而非文本框，避免用户填 "false" 字符串被非空判断误判为开启
const booleanSelectOptions = computed(() => [
  { label: t('common.true'), value: true },
  { label: t('common.false'), value: false },
])

const showInfoModal = ref(false)
const protocolInfoName = ref('')
const protocolInfoData = ref(null)

// 连接诊断（UX）
const showDiag = ref(false)
const diagProtocol = ref('')
const diagLoading = ref(false)
const diagResult = ref(null)
const diagHasWarn = computed(() => !!(diagResult.value?.has_warn || (diagResult.value?.checks || []).some(c => c.warn)))
const diagOutHost = ref('')
const diagOutPort = ref(1883)
const diagOutLoading = ref(false)
const diagOutResult = ref(null)

async function runDiagnose(name) {
  diagProtocol.value = name
  showDiag.value = true
  diagLoading.value = true
  diagResult.value = null
  try {
    diagResult.value = await api.diagnoseProtocol(name)
  } catch (e) {
    message.error(t('protocols.diagFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally {
    diagLoading.value = false
  }
}

async function runOutboundTest() {
  if (!diagOutHost.value || !diagOutPort.value) return
  diagOutLoading.value = true
  diagOutResult.value = null
  try {
    diagOutResult.value = await api.diagnoseOutbound(diagOutHost.value, Number(diagOutPort.value))
  } catch (e) {
    diagOutResult.value = { ok: false, error: e.response?.data?.error || e.message }
  } finally {
    diagOutLoading.value = false
  }
}
const protocolConfigData = ref(null)
const loadingInfo = ref(false)

const configInfoColumns = computed(() => [
  { title: t('protocols.param'), key: 'key', width: 140 },
  { title: t('common.type'), key: 'type', width: 100 },
  { title: t('protocols.defaultValue'), key: 'default', width: 120 },
  { title: t('common.description'), key: 'description' },
])

const configInfoRows = computed(() => {
  if (!protocolConfigData.value) return []
  return Object.entries(protocolConfigData.value)
    .filter(([_, info]) => info !== null && info !== undefined)
    .map(([key, info]) => ({
      key,
      type: (info && info.type) || '-',
      default: (info && info.default) ?? '-',
      description: (info && info.description) || '-',
    }))
})

// ---- Progress Modal State ----
const showProgressModal = ref(false)
const progressMode = ref('') // 'single-start' | 'single-stop' | 'batch-start' | 'batch-stop'
const progressTarget = ref('')
const progressSteps = ref([])
const progressError = ref('')
const progressDone = ref(false)

// Batch state
const batchItems = ref([])
const batchCurrent = ref(0)
const batchTotal = ref(0)
const batchHasError = ref(false)

const progressModalTitle = computed(() => {
  if (progressMode.value === 'single-start') return progressDone.value
    ? (progressError.value ? t('protocols.startErrorTitle') : t('protocols.startSuccessTitle'))
    : t('protocols.startingTitle')
  if (progressMode.value === 'single-stop') return progressDone.value
    ? (progressError.value ? t('protocols.stopErrorTitle') : t('protocols.stopSuccessTitle'))
    : t('protocols.stoppingTitle')
  if (progressMode.value === 'batch-start') return progressDone.value
    ? t('protocols.batchSuccessTitle')
    : t('protocols.batchStartingTitle')
  if (progressMode.value === 'batch-stop') return progressDone.value
    ? t('protocols.batchSuccessTitle')
    : t('protocols.batchStoppingTitle')
  return ''
})

const batchPercentage = computed(() => {
  if (batchTotal.value === 0) return 0
  return Math.round((batchCurrent.value / batchTotal.value) * 100)
})

function getStepOpacity(idx) {
  const step = progressSteps.value[idx]
  if (!step) return 0.4
  if (step.status === 'done' || step.status === 'active' || step.status === 'error') return 1
  return 0.4
}

function getStepBg(idx) {
  const step = progressSteps.value[idx]
  if (!step) return '#f1f5f9'
  if (step.status === 'done') return '#18a058'
  if (step.status === 'active') return '#2080f0'
  if (step.status === 'error') return '#d03050'
  return '#f1f5f9'
}

function getStepColor(idx) {
  const step = progressSteps.value[idx]
  if (!step) return '#94a3b8'
  if (step.status === 'done' || step.status === 'active' || step.status === 'error') return '#fff'
  return '#94a3b8'
}

function closeProgressModal() {
  showProgressModal.value = false
  progressMode.value = ''
  progressSteps.value = []
  progressError.value = ''
  progressDone.value = false
  batchItems.value = []
  batchCurrent.value = 0
  batchTotal.value = 0
  batchHasError.value = false
}

// Animate steps for single protocol start/stop
async function animateSteps(name, action) {
  const isStart = action === 'start'
  const stepLabels = isStart
    ? [t('protocols.startStepInit'), t('protocols.startStepPort'), t('protocols.startStepEngine'), t('protocols.startStepReady')]
    : [t('protocols.startStepInit'), t('protocols.startStepEngine'), t('protocols.startStepReady')]

  progressSteps.value = stepLabels.map(label => ({ label, status: 'pending' }))
  progressError.value = ''
  progressDone.value = false

  // Step 1: Init
  progressSteps.value[0].status = 'active'
  await delay(400)
  progressSteps.value[0].status = 'done'

  // Step 2: Port / Engine
  progressSteps.value[1].status = 'active'
  await delay(350)

  // Actual API call happens in parallel with step animation
  return { stepLabels }
}

async function finishStepsSuccess() {
  // Mark remaining steps as done
  for (let i = 0; i < progressSteps.value.length; i++) {
    if (progressSteps.value[i].status !== 'done') {
      progressSteps.value[i].status = 'active'
      await delay(250)
      progressSteps.value[i].status = 'done'
    }
  }
  progressDone.value = true
}

async function finishStepsError(error) {
  // Mark current active step as error, remaining as pending
  for (const step of progressSteps.value) {
    if (step.status === 'active') step.status = 'error'
    else if (step.status === 'pending') break
  }
  progressError.value = error
  progressDone.value = true
}

function delay(ms) {
  return new Promise(resolve => setTimeout(resolve, ms))
}

async function loadData() {
  dataLoading.value = true
  try {
    const res = await api.getProtocols()
    protocols.value = res || []
  } catch (e) {
    message.error(t('protocols.loadFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { dataLoading.value = false }
}

// ---- Single Protocol Start with Progress ----
// FIXED(UX-06): 确认框/进度弹窗用 display_name（如 "OPC-UA"），不再暴露内部标识 "opcua"
function protoDisplayName(name) {
  const p = protocols.value.find(x => x.name === name)
  return p?.display_name || name
}

async function quickStart(name) {
  dialog.warning({
    title: t('protocols.confirmStart'),
    content: t('protocols.confirmStartDesc', { name: protoDisplayName(name) }),
    positiveText: t('common.start'),
    negativeText: t('common.cancel'),
    onPositiveClick: () => {
      doStartProtocol(name, null)
    }
  })
}

async function doStartProtocol(name, config) {
  startingProtocol.value = name
  progressMode.value = 'single-start'
  progressTarget.value = protoDisplayName(name)
  showProgressModal.value = true

  // Start step animation
  const stepLabels = [t('protocols.startStepInit'), t('protocols.startStepPort'), t('protocols.startStepEngine'), t('protocols.startStepReady')]
  progressSteps.value = stepLabels.map(label => ({ label, status: 'pending' }))
  progressError.value = ''
  progressDone.value = false

  // Animate step 1 (init)
  progressSteps.value[0].status = 'active'
  await delay(400)
  progressSteps.value[0].status = 'done'

  // Animate step 2 (port) - start API call in parallel
  progressSteps.value[1].status = 'active'
  const apiPromise = api.startProtocol(name, config)

  await delay(350)
  progressSteps.value[1].status = 'done'

  // Step 3 (engine) - wait for API
  progressSteps.value[2].status = 'active'

  try {
    const res = await apiPromise
    progressSteps.value[2].status = 'done'

    // Step 4 (ready)
    progressSteps.value[3].status = 'active'
    await delay(300)
    progressSteps.value[3].status = 'done'
    progressDone.value = true

    if (res.port_changed) {
      message.warning(res.message, { duration: 6000 })
    }
    await loadData()
  } catch (e) {
    const errMsg = e.response?.data?.detail || e.message
    progressSteps.value[2].status = 'error'
    progressError.value = t('protocols.startErrorDesc', { name: protoDisplayName(name), error: errMsg })
    progressDone.value = true
  } finally {
    startingProtocol.value = null
  }
}

// ---- Single Protocol Stop with Progress ----
async function stopProtocol(name) {
  dialog.warning({
    title: t('protocols.confirmStop'),
    content: t('protocols.confirmStopDesc', { name: protoDisplayName(name) }),
    positiveText: t('common.stop'),
    negativeText: t('common.cancel'),
    onPositiveClick: () => {
      doStopProtocol(name)
    }
  })
}

async function doStopProtocol(name) {
  stoppingProtocol.value = name
  progressMode.value = 'single-stop'
  progressTarget.value = protoDisplayName(name)
  showProgressModal.value = true

  const stepLabels = [t('protocols.startStepInit'), t('protocols.startStepEngine'), t('protocols.startStepReady')]
  progressSteps.value = stepLabels.map(label => ({ label, status: 'pending' }))
  progressError.value = ''
  progressDone.value = false

  progressSteps.value[0].status = 'active'
  await delay(300)
  progressSteps.value[0].status = 'done'

  progressSteps.value[1].status = 'active'
  try {
    await api.stopProtocol(name)
    progressSteps.value[1].status = 'done'

    progressSteps.value[2].status = 'active'
    await delay(250)
    progressSteps.value[2].status = 'done'
    progressDone.value = true

    await loadData()
  } catch (e) {
    const errMsg = e.response?.data?.detail || e.message
    progressSteps.value[1].status = 'error'
    progressError.value = t('protocols.stopErrorDesc', { name, error: errMsg })
    progressDone.value = true
  } finally {
    stoppingProtocol.value = null
  }
}

// ---- Batch Start with Progress ----
async function startAll() {
  const stopped = protocols.value.filter(p => p.status !== 'running')
  if (!stopped.length) { message.info(t('protocols.allRunning')); return }
  dialog.warning({
    title: t('protocols.confirmStartAll'),
    content: t('protocols.confirmStartAllDesc', { count: stopped.length }),
    positiveText: t('common.start'),
    negativeText: t('common.cancel'),
    onPositiveClick: () => {
      doStartAll(stopped)
    }
  })
}

async function doStartAll(stopped) {
  startingAll.value = true
  progressMode.value = 'batch-start'
  batchTotal.value = stopped.length
  batchCurrent.value = 0
  batchHasError.value = false
  batchItems.value = stopped.map(p => ({
    name: p.name,
    displayName: p.display_name || p.name,
    status: 'pending'
  }))
  showProgressModal.value = true
  progressDone.value = false

  // FIXED(UX-02, 社区实测 v1.22.11): 批量启动重构 ——
  // ① 4 并发取代串行 + delay(200)（36 个协议从 ~80s 降到 ~20s 级）
  // ② 弹窗提供"取消"入口，中断后已启动的协议保留，未启动的标记"已跳过"
  // ③ 失败项保存并展示具体原因（端口冲突/依赖缺失等），支持"重试失败项"
  batchCancelRequested.value = false
  const { success, fail } = await runBatchPool(batchItems.value, (n) => api.startProtocol(n, null))

  if (batchCancelRequested.value) {
    message.warning(t('protocols.batchCanceledDesc'))
  }
  batchHasError.value = fail > 0
  progressDone.value = true
  startingAll.value = false

  if (fail > 0 && success > 0) {
    message.warning(t('protocols.batchPartialDesc', { success, fail }))
  } else if (success > 0 && fail === 0) {
    message.success(t('protocols.batchSuccessDesc', { success }))
  }

  await loadData()
}

// FIXED(UX-02): 批量执行池 —— 有限并发 + 取消标志 + 失败原因捕获
const batchCancelRequested = ref(false)

function cancelBatch() {
  batchCancelRequested.value = true
}

async function runBatchPool(jobs, apiCall) {
  let idx = 0
  let success = 0
  let fail = 0
  async function worker() {
    while (idx < jobs.length && !batchCancelRequested.value) {
      const i = idx++
      jobs[i].status = 'active'
      try {
        await apiCall(jobs[i].name)
        jobs[i].status = 'success'
        success++
      } catch (e) {
        jobs[i].status = 'error'
        jobs[i].detail = e?.response?.data?.detail || e?.message || 'error'
        fail++
      }
      batchCurrent.value = Math.min(idx, jobs.length)
    }
  }
  await Promise.all(Array.from({ length: Math.min(4, jobs.length) }, worker))
  // 取消后把未执行的项标记为"已跳过"
  if (batchCancelRequested.value) {
    for (const j of jobs) {
      if (j.status === 'pending' || j.status === 'active') { j.status = 'canceled'; batchCurrent.value++ }
    }
  }
  return { success, fail }
}

// FIXED(UX-02): 一键"重试失败项"
async function retryFailedBatch() {
  const failed = batchItems.value.filter(j => j.status === 'error')
  if (!failed.length) return
  batchCancelRequested.value = false
  progressDone.value = false
  failed.forEach(j => { j.status = 'pending'; j.detail = '' })
  const { success, fail } = await runBatchPool(failed, (n) => api.startProtocol(n, null))
  progressDone.value = true
  if (fail > 0) {
    message.warning(t('protocols.batchPartialDesc', { success, fail }))
  } else {
    message.success(t('protocols.batchSuccessDesc', { success }))
  }
  await loadData()
}

// ---- Batch Stop with Progress ----
async function stopAll() {
  const running = protocols.value.filter(p => p.status === 'running')
  if (!running.length) { message.info(t('protocols.allStopped')); return }
  dialog.warning({
    title: t('protocols.confirmStopAll'),
    content: t('protocols.confirmStopAllDesc', { count: running.length }),
    positiveText: t('common.stop'),
    negativeText: t('common.cancel'),
    onPositiveClick: () => {
      doStopAll(running)
    }
  })
}

async function doStopAll(running) {
  stoppingAll.value = true
  progressMode.value = 'batch-stop'
  batchTotal.value = running.length
  batchCurrent.value = 0
  batchHasError.value = false
  batchItems.value = running.map(p => ({
    name: p.name,
    displayName: p.display_name || p.name,
    status: 'pending'
  }))
  showProgressModal.value = true
  progressDone.value = false

  batchCancelRequested.value = false
  const { success, fail } = await runBatchPool(batchItems.value, (n) => api.stopProtocol(n))

  if (batchCancelRequested.value) {
    message.warning(t('protocols.batchCanceledDesc'))
  }
  batchHasError.value = fail > 0
  progressDone.value = true
  stoppingAll.value = false

  if (fail > 0 && success > 0) {
    message.warning(t('protocols.stopAllPartial', { success, fail }))
  } else if (success > 0 && fail === 0) {
    message.success(t('protocols.stopAllSuccess', { count: success }))
  }

  await loadData()
}

async function showProtocolInfo(name) {
  protocolInfoName.value = name
  showInfoModal.value = true
  loadingInfo.value = true
  protocolInfoData.value = null
  protocolConfigData.value = null
  try {
    const results = await Promise.allSettled([
      api.getProtocolInfo(),
      api.getProtocolConfig(name),
    ])
    const infoRes = results[0].status === 'fulfilled' ? results[0].value : {}
    const configRes = results[1].status === 'fulfilled' ? results[1].value : {}
    if (results[0].status === 'rejected') message.warning(t('protocols.infoLoadFailed'))
    if (results[1].status === 'rejected') message.warning(t('protocols.configLoadFailed'))
    const infoList = Array.isArray(infoRes) ? infoRes : (infoRes.protocols || [])
    const found = infoList.find(p => p.name === name) || protocols.value.find(p => p.name === name) || { name }
    protocolInfoData.value = found
    protocolConfigData.value = configRes.properties || configRes.config_schema?.properties || (Object.keys(configRes).length > 0 ? configRes : {})
  } catch (e) {
    protocolInfoData.value = protocols.value.find(p => p.name === name) || { name }
    protocolConfigData.value = {}
  } finally { loadingInfo.value = false }
}

function openAdvanced(p) {
  advancedProtocol.value = p
  try {
    const properties = (p.config_schema || {}).properties || {}
    const running = p.status === 'running'
    // 运行中回显实际生效配置；已停止则留空，仅用占位符提示默认值，
    // 避免把 schema 里的过期默认端口（如 HTTP 8080）当成用户输入提交。
    advancedDefaults.value = p.running_config || {}
    const next = {}
    for (const [key, info] of Object.entries(properties)) {
      if (!info || typeof info !== 'object' || !info.type) continue
      if (!running) {
        next[key] = null
        continue
      }
      const actual = p.running_config ? p.running_config[key] : undefined
      if (info.type === 'boolean') {
        next[key] = (actual === undefined || actual === null)
          ? (info.default ?? false)
          : coerceBoolean(actual, info.default ?? false)
      } else {
        next[key] = (actual !== undefined && actual !== null && actual !== '') ? actual : (info.default ?? null)
      }
    }
    advancedConfig.value = next
  } catch (e) {
    advancedConfig.value = {}
    advancedDefaults.value = {}
  }
  showAdvanced.value = true
}

async function startWithConfig() {
  starting.value = true
  try {
    const config = {}
    for (const [key, info] of advancedConfigEntries.value) {
      const value = advancedConfig.value[key]
      // 留空 = 使用平台默认值，由后端合并 get_protocol_defaults，避免触发协议内部旧默认端口
      if (value === '' || value === null || value === undefined) continue
      if (info.type === 'boolean') {
        config[key] = coerceBoolean(value, info.default ?? false)
      } else if (info.type === 'number' || info.type === 'integer') {
        const num = Number(value)
        if (!Number.isNaN(num)) config[key] = num
      } else if (info.enum && info.enum.length) {
        config[key] = value
      } else {
        config[key] = String(value)
      }
    }
    showAdvanced.value = false
    // 全部留空时传 null，让后端直接使用当前配置默认值（如 HTTP 18080 / S7Plus 10202）
    await doStartProtocol(advancedProtocol.value.name, Object.keys(config).length ? config : null)
  } catch (e) {
    message.error(t('protocols.startFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally {
    starting.value = false
  }
}

const windowWidth = ref(window.innerWidth)
function onResize() { windowWidth.value = window.innerWidth }

const responsiveCols = computed(() => {
  if (windowWidth.value < 768) return 1
  if (windowWidth.value < 1200) return 2
  return 3
})

const { getConnection } = useWebSocketPool()

onMounted(() => {
  loadData()
  // FIXED(社区反馈 2026-12-24 UX): P1-7 Docker 端口映射提示数据源
  api.getHealth().then(h => { inContainer.value = !!(h && (h.in_container || h.data?.in_container)) }).catch(() => {})
  wsConn = getConnection('protocols-devices', () => api.createDeviceWs())
  wsConn.subscribe({
    onMessage: (msg) => {
      if (msg.type === 'devices') {
        if (wsLoadDataTimer) clearTimeout(wsLoadDataTimer)
        wsLoadDataTimer = setTimeout(() => { loadData() }, 300)
      }
    }
  })
  wsConn.connect()
  window.addEventListener('resize', onResize)
})

onUnmounted(() => {
  if (wsConn) { wsConn.disconnect(); wsConn = null }
  if (wsLoadDataTimer) { clearTimeout(wsLoadDataTimer); wsLoadDataTimer = null }
  window.removeEventListener('resize', onResize)
})

let wsConn = null
let wsLoadDataTimer = null
</script>

<style scoped>
@keyframes pulse {
  0% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.5; transform: scale(1.3); }
  100% { opacity: 1; transform: scale(1); }
}
</style>
