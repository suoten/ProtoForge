<template>
  <n-space vertical>
    <n-space justify="space-between" align="center">
      <div>
        <div class="pf-section-title">{{ t('scenarios.title') }}</div>
        <div class="pf-section-desc">{{ t('scenarios.subtitle') }}</div>
      </div>
      <n-space>
        <n-button v-if="selectedIds.length > 0" type="primary" @click="batchStart" :loading="batchLoading">
          <template #icon><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3"/></svg></template>
          {{ t('scenarios.startSelected', { count: selectedIds.length }) }}
        </n-button>
        <n-button v-if="selectedIds.length > 0" type="warning" @click="batchStop" :loading="batchLoading">
          <template #icon><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg></template>
          {{ t('scenarios.stopSelected', { count: selectedIds.length }) }}
        </n-button>
        <n-button @click="startAllScenes" :loading="batchLoading">
          <template #icon><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3"/></svg></template>
          {{ t('scenarios.startAll') }}
        </n-button>
        <n-button @click="stopAllScenes" :loading="batchLoading">
          <template #icon><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg></template>
          {{ t('scenarios.stopAll') }}
        </n-button>
        <n-button tertiary @click="showImportModal = true">{{ t('scenarios.importScene') }}</n-button>
        <n-button type="primary" @click="showCreateModal = true">{{ t('scenarios.createScene') }}</n-button>
        <n-button tertiary @click="createSampleScenario" :loading="sampleCreating">{{ t('scenarios.createSample') }}</n-button>
      </n-space>
    </n-space>

    <n-data-table v-if="scenarios.length > 0" :columns="columns" :data="scenarios" :bordered="false"
      :pagination="{ pageSize: 15 }" :row-key="row => row.id" :loading="dataLoading"
      v-model:checked-row-keys="selectedIds" :single-line="false" />

    <n-card v-else style="text-align:center;padding:40px">
      <svg viewBox="0 0 24 24" width="48" height="48" fill="none" stroke="#cbd5e1" stroke-width="1.5" style="margin-bottom:16px"><path d="M6 3v12 M18 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M18 6a9 9 0 0 1-9 9"/></svg>
      <div class="pf-section-title" style="font-size:16px">{{ t('scenarios.noScenarios') }}</div>
      <div style="margin-top: 12px">
        <n-text depth="3">{{ t('scenarios.noScenariosDesc') }}</n-text>
      </div>
      <div style="margin-top: 16px">
        <n-space>
          <n-button type="primary" @click="showCreateModal = true">{{ t('scenarios.createScene') }}</n-button>
          <n-button tertiary @click="createSampleScenario" :loading="sampleCreating">{{ t('scenarios.createSample') }}</n-button>
        </n-space>
      </div>
    </n-card>

    <n-modal v-model:show="showCreateModal" preset="card" :title="t('scenarios.createScene')" style="width:min(500px, 90vw)">
      <n-form ref="createFormRef" :model="newScenario" :rules="createRules" label-placement="left" label-width="80">
        <n-form-item :label="t('scenarios.sceneId')" path="id">
          <n-input v-model:value="newScenario.id" :placeholder="t('scenarios.sceneIdPlaceholder')" />
        </n-form-item>
        <n-form-item :label="t('scenarios.sceneName')" path="name">
          <n-input v-model:value="newScenario.name" :placeholder="t('scenarios.sceneNamePlaceholder')" />
        </n-form-item>
        <n-form-item :label="t('common.description')">
          <n-input v-model:value="newScenario.description" type="textarea" />
        </n-form-item>
      </n-form>
      <template #action>
        <n-space>
          <n-button @click="cancelCreateScenario">{{ t('common.cancel') }}</n-button>
          <n-button type="primary" @click="createScenario" :loading="creating">{{ t('common.create') }}</n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal v-model:show="showImportModal" preset="card" :title="t('scenarios.importScene')" style="width:min(500px, 90vw)">
      <n-space vertical>
        <n-alert type="info" :bordered="false">{{ t('scenarios.importHint') }}</n-alert>
        <!-- v1.22.0: 内置示例场景一键导入（社区案例：水厂加药联动） -->
        <div v-if="scenarioExamples.length" style="font-size:13px">
          <div style="font-weight:600;margin-bottom:4px">{{ t('scenarios.examplesTitle') }}</div>
          <n-button v-for="ex in scenarioExamples" :key="ex.key" size="small" style="margin:0 6px 6px 0"
                    @click="importJson = JSON.stringify(ex.config, null, 2)">
            {{ ex.label }}
          </n-button>
        </div>
        <n-input v-model:value="importJson" type="textarea" :rows="8" :placeholder="t('scenarios.importPlaceholder')" />
      </n-space>
      <template #action>
        <n-space>
          <n-button @click="cancelImportScenario">{{ t('common.cancel') }}</n-button>
          <n-button type="primary" @click="importScenario" :loading="importing">{{ t('common.import') }}</n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal v-model:show="showSnapshotModal" preset="card" :title="t('scenarios.snapshot')" style="width:min(700px, 90vw)">
      <n-data-table :columns="snapshotColumns" :data="snapshotDevices" :bordered="false" size="small"
        :pagination="{ pageSize: 10 }" />
    </n-modal>
  </n-space>
</template>

<script setup>
import { ref, computed, h, onMounted } from 'vue'
import { NSpace, NButton, NDataTable, NModal, NForm, NFormItem, NInput, NTag, NAlert, NCard, NText, useMessage, useDialog } from 'naive-ui'
import api from '../api.js'
import { useI18n } from '../i18n.js'
import { scenarioExamples } from '../scenarioExamples.js'  // v1.22.0: 内置示例场景一键导入

import { useRouter } from 'vue-router'

const router = useRouter()
const message = useMessage()
const { t } = useI18n()
const dialog = useDialog()
const scenarios = ref([])
const dataLoading = ref(false)
const selectedIds = ref([])
const batchLoading = ref(false)
const showCreateModal = ref(false)
const showImportModal = ref(false)
const showSnapshotModal = ref(false)
const creating = ref(false)
const importing = ref(false)
const importJson = ref('')
const snapshotDevices = ref([])
const togglingIds = ref(new Set())
const deletingIds = ref(new Set())
const newScenario = ref({ id: '', name: '', description: '', devices: [], rules: [] })
const createFormRef = ref(null)
const createRules = computed(() => ({
  id: [{ required: true, message: t('scenarios.idRequired'), trigger: 'blur' }],
  name: [{ required: true, message: t('scenarios.nameRequired'), trigger: 'blur' }],
}))

const columns = computed(() => [
  { type: 'selection' },
  { title: 'ID', key: 'id', width: 150 },
  { title: t('common.name'), key: 'name', width: 180 },
  { title: t('scenarios.deviceCount'), key: 'device_count', width: 80, render: (row) => row.device_count ?? (row.devices || []).length },
  { title: t('scenarios.ruleCount'), key: 'rule_count', width: 80, render: (row) => row.rule_count ?? (row.rules || []).length },
  {
    title: t('common.status'), key: 'status', width: 100,
    render: (row) => {
      const map = { running: 'success', stopped: 'default', error: 'error' }
      const labels = { running: t('common.running'), stopped: t('common.stopped'), error: t('common.error') }
      return h(NTag, { type: map[row.status] || 'default', size: 'small' }, () => labels[row.status] || row.status)
    }
  },
  {
    title: t('common.action'), key: 'actions', width: 380,
    render: (row) => h(NSpace, { size: 'small' }, () => [
      row.status !== 'running'
        ? h(NButton, { size: 'small', type: 'primary', loading: togglingIds.value.has(row.id), onClick: () => startScene(row.id) }, () => t('common.start'))
        : h(NButton, { size: 'small', type: 'warning', loading: togglingIds.value.has(row.id), onClick: () => stopScene(row.id) }, () => t('common.stop')),
      h(NButton, { size: 'small', onClick: () => editScene(row.id) }, () => t('common.edit')),
      h(NButton, { size: 'small', onClick: () => exportScene(row.id) }, () => t('common.export')),
      h(NButton, { size: 'small', onClick: () => viewSnapshot(row.id) }, () => t('scenarios.snapshot')),
      h(NButton, { size: 'small', type: 'error', onClick: () => confirmDelete(row) }, () => t('common.delete')),
    ])
  },
])

const snapshotColumns = computed(() => [
  { title: t('scenarios.deviceId'), key: 'id', width: 150 },
  { title: t('common.name'), key: 'name', width: 150 },
  { title: t('common.protocol'), key: 'protocol', width: 100 },
  { title: t('common.status'), key: 'status', width: 80 },
  { title: t('common.pointCount'), key: 'points', width: 80, render: (row) => row.points?.length || 0 },
])

function goDashboard() {
  router.push('/')
}

function editScene(id) {
  router.push(`/scenario/${id}`)
}

async function loadData() {
  dataLoading.value = true
  try {
    const res = await api.getScenarios()
    scenarios.value = res || []
  } catch (e) {
    message.error(t('scenarios.loadFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { dataLoading.value = false }
}

async function batchStart() {
  if (!selectedIds.value.length) { message.info(t('scenarios.selectToStart')); return }
  dialog.info({
    title: t('scenarios.confirmBatchStart'),
    content: t('scenarios.confirmBatchStartDesc', { count: selectedIds.value.length }),
    positiveText: t('common.start'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      batchLoading.value = true
      const results = await Promise.allSettled(selectedIds.value.map(id => api.startScenario(id)))
      let ok = 0, fail = 0
      results.forEach((r, i) => {
        if (r.status === 'fulfilled') ok++
        else { fail++; message.warning(t('scenarios.sceneStartFailed', { id: selectedIds.value[i] }) + ': ' + (r.reason?.response?.data?.detail || r.reason?.message || t('common.error'))) }
      })
      const msg = t('scenarios.startedCount', { count: ok }) + (fail ? t('common.separator') + t('scenarios.failedCount', { count: fail }) : '')
      if (fail > 0 && ok === 0) message.error(msg)
      else if (fail > 0) message.warning(msg)
      else message.success(msg)
      await loadData()
      batchLoading.value = false  // FIXED: W12 - reset loading after loadData
      selectedIds.value = []  // FIXED: W12 - clear selection after loadData succeeds
    }
  })
}

async function batchStop() {
  if (!selectedIds.value.length) { message.info(t('scenarios.selectToStop')); return }
  dialog.warning({
    title: t('scenarios.confirmBatchStop'),
    content: t('scenarios.confirmBatchStopDesc', { count: selectedIds.value.length }),
    positiveText: t('common.stop'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      batchLoading.value = true
      const results = await Promise.allSettled(selectedIds.value.map(id => api.stopScenario(id)))
      let ok = 0, fail = 0
      results.forEach((r, i) => {
        if (r.status === 'fulfilled') ok++
        else { fail++; message.warning(t('scenarios.sceneStopFailed', { id: selectedIds.value[i] }) + ': ' + (r.reason?.response?.data?.detail || r.reason?.message || t('common.error'))) }
      })
      const msg = t('scenarios.stoppedCount', { count: ok }) + (fail ? t('common.separator') + t('scenarios.failedCount', { count: fail }) : '')
      if (fail > 0 && ok === 0) message.error(msg)
      else if (fail > 0) message.warning(msg)
      else message.success(msg)
      await loadData()
      batchLoading.value = false  // FIXED: W12 - reset loading after loadData
      selectedIds.value = []  // FIXED: W12 - clear selection after loadData succeeds
    }
  })
}

async function startAllScenes() {
  const running = scenarios.value.filter(s => s.status !== 'running')
  if (!running.length) { message.info(t('scenarios.allRunning')); return }
  dialog.warning({
    title: t('scenarios.confirmStartAll'),
    content: t('scenarios.confirmStartAllDesc', { count: running.length }),
    positiveText: t('common.start'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      batchLoading.value = true
      let ok = 0, fail = 0
      try {
      const results = await Promise.allSettled(running.map(sc => api.startScenario(sc.id)))
      results.forEach((r, i) => {
        if (r.status === 'fulfilled') ok++
        else { fail++; message.warning(t('scenarios.sceneStartFailed', { id: running[i].name }) + ': ' + (r.reason?.response?.data?.detail || r.reason?.message || t('common.error'))) }
      })
      } finally {
        batchLoading.value = false
      }
      if (fail > 0) { message.warning(t('scenarios.startAllPartial', { success: ok, fail })) } else { message.success(t('scenarios.startedCount', { count: ok })) }
      await loadData()
      selectedIds.value = []  // FIXED: W12 - clear selection after loadData succeeds
    }
  })
}

async function stopAllScenes() {
  const running = scenarios.value.filter(s => s.status === 'running')
  if (!running.length) { message.info(t('scenarios.noRunning')); return }
  dialog.warning({
    title: t('scenarios.confirmStopAll'),
    content: t('scenarios.confirmStopAllDesc', { count: running.length }),
    positiveText: t('common.stop'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      batchLoading.value = true
      let ok = 0, fail = 0
      try {
      const results = await Promise.allSettled(running.map(sc => api.stopScenario(sc.id)))
      results.forEach((r, i) => {
        if (r.status === 'fulfilled') ok++
        else { fail++; message.warning(t('scenarios.sceneStopFailed', { id: running[i].name }) + ': ' + (r.reason?.response?.data?.detail || r.reason?.message || t('common.error'))) }
      })
      } finally {
        batchLoading.value = false
      }
      if (fail > 0) { message.warning(t('scenarios.stopAllPartial', { success: ok, fail })) } else { message.success(t('scenarios.stoppedCount', { count: ok })) }
      await loadData()
      selectedIds.value = []  // FIXED: W12 - clear selection after loadData succeeds
    }
  })
}

function cancelCreateScenario() {
  showCreateModal.value = false
  newScenario.value = { id: '', name: '', description: '', devices: [], rules: [] }
}

async function createScenario() {
  try { await createFormRef.value?.validate() } catch { return }
  creating.value = true
  try {
    await api.createScenario(newScenario.value)
    showCreateModal.value = false
    newScenario.value = { id: '', name: '', description: '', devices: [], rules: [] }
    message.success(t('scenarios.createSuccess'))
    await loadData()
  } catch (e) {
    message.error(t('scenarios.createFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally {
    creating.value = false
  }
}

function cancelImportScenario() {
  showImportModal.value = false
  importJson.value = ''
}

async function importScenario() {
  if (!importJson.value.trim()) {
    message.warning(t('scenarios.importJsonRequired'))
    return
  }
  importing.value = true
  try {
    const config = JSON.parse(importJson.value)
    // FIXED(UX-05, 社区实测 v1.22.11): 校验提示改为完整中文，不再拼接英文 JS 报错片段
    if (!config || typeof config !== 'object' || Array.isArray(config)) {
      message.error(t('scenarios.jsonMustBeObject'))
      return
    }
    const missing = []
    if (!config.id) missing.push('id')
    if (!config.name) missing.push('name')
    if (missing.length) {
      message.error(t('scenarios.jsonMissingFields', { fields: missing.join('、') }))
      return
    }
    await api.importScenario(config)
    showImportModal.value = false
    importJson.value = ''
    message.success(t('scenarios.importSuccess'))
    await loadData()
  } catch (e) {
    if (e instanceof SyntaxError) {
      // JSON 语法错误：给中文引导语，原始报错放控制台供高级用户排查
      console.warn('[importScenario] JSON parse error:', e.message)
      message.error(t('scenarios.jsonSyntaxError'), { duration: 6000 })
    } else {
      message.error(t('scenarios.importFailed') + ': ' + (e.response?.data?.detail || e.message))
    }
  } finally {
    importing.value = false  // FIXED: W13 - reset importing state in finally to cover JSON validation failures
  }
}

async function startScene(id) {
  dialog.info({
    title: t('scenarios.confirmStart'),
    content: t('scenarios.confirmStartDesc'),
    positiveText: t('common.start'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      togglingIds.value.add(id)
      try {
        await api.startScenario(id)
        message.success(t('scenarios.sceneStarted'))
        await loadData()
      } catch (e) {
        message.error(t('scenarios.startFailed') + ': ' + (e.response?.data?.detail || e.message))
      } finally { togglingIds.value.delete(id) }
    },
  })
}

async function stopScene(id) {
  dialog.warning({
    title: t('scenarios.confirmStopScene'),
    content: t('scenarios.confirmStopSceneDesc'),
    positiveText: t('common.stop'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      togglingIds.value.add(id)
      try {
        await api.stopScenario(id)
        message.success(t('scenarios.sceneStopped'))
        await loadData()
      } catch (e) {
        message.error(t('scenarios.stopFailed') + ': ' + (e.response?.data?.detail || e.message))
      } finally { togglingIds.value.delete(id) }
    },
  })
}

async function exportScene(id) {
  try {
    const res = await api.exportScenario(id)
    const blob = new Blob([JSON.stringify(res, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `scenario_${id}.json`
    a.click()
    URL.revokeObjectURL(url)
    message.success(t('scenarios.exportSuccess'))
  } catch (e) {
    message.error(t('scenarios.exportFailed') + ': ' + (e.response?.data?.detail || e.message))
  }
}

async function viewSnapshot(id) {
  try {
    const res = await api.getScenarioSnapshot(id)
    snapshotDevices.value = res.devices || []
    showSnapshotModal.value = true
  } catch (e) {
    message.error(t('scenarios.snapshotFailed') + ': ' + (e.response?.data?.detail || e.message))
  }
}

function confirmDelete(row) {
  deleteScenario(row.id)  // FIXED: removed duplicate confirmation dialog - deleteScenario already shows confirmation
}

async function deleteScenario(id) {
  dialog.warning({
    title: t('common.confirmDelete'),
    content: t('scenarios.confirmDeleteDesc'),
    positiveText: t('common.delete'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      deletingIds.value.add(id)
      try {
        await api.deleteScenario(id)
        message.success(t('scenarios.sceneDeleted'))
        await loadData()
      } catch (e) {
        message.error(t('common.deleteFailed') + ': ' + (e.response?.data?.detail || e.message))
      } finally { deletingIds.value.delete(id) }
    }
  })
}

// ========== 示例场景（UX：一键生成演示设备 + 阈值联动规则） ==========
const sampleCreating = ref(false)

async function createSampleScenario() {
  sampleCreating.value = true
  try {
    const stamp = Date.now().toString(36)
    const deviceId = `demo-temp-${stamp}`
    await api.createDevice({
      id: deviceId,
      name: t('scenarios.sampleDeviceName'),
      protocol: 'modbus_tcp',
      protocol_config: { host: '0.0.0.0', port: 15020, slave_id: 1 },
      points: [
        { name: 'temperature', address: '100', data_type: 'float32', access: 'rw', generator_type: 'sine', min_value: 20, max_value: 95, unit: '°C', description: t('scenarios.samplePointTemp') },
        { name: 'alarm', address: '110', data_type: 'bool', access: 'rw', generator_type: 'fixed', fixed_value: false, description: t('scenarios.samplePointAlarm') },
      ],
    })
    await api.createScenario({
      id: `demo-scene-${stamp}`,
      name: t('scenarios.sampleSceneName'),
      description: t('scenarios.sampleSceneDesc'),
      devices: [],
      rules: [{
        id: `demo-rule-${stamp}`,
        name: t('scenarios.sampleRuleName'),
        rule_type: 'threshold',
        source_device_id: deviceId,
        source_point: 'temperature',
        condition: { operator: '>', value: 80, cooldown: 10 },
        target_device_id: deviceId,
        target_point: 'alarm',
        target_value: 'true',
        enabled: true,
      }],
    })
    message.success(t('scenarios.sampleCreated'))
    await loadData()
  } catch (e) {
    message.error(t('scenarios.createFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { sampleCreating.value = false }
}

onMounted(loadData)
</script>
