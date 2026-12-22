<template>
  <n-modal :show="show" preset="card" :title="t('templates.sclImportTitle')" style="width:min(960px, 95vw)" @update:show="v => $emit('update:show', v)">
    <n-space vertical size="large">
      <n-alert type="info" :bordered="false">
        <div style="font-size:13px; line-height:1.7">{{ t('templates.sclImportHint') }}</div>
      </n-alert>

      <n-space align="center">
        <n-upload :show-file-list="false" accept=".icd,.cid,.scd,.scl" @change="handleFileUpload">
          <n-button size="small">{{ t('templates.sclChooseFile') }}</n-button>
        </n-upload>
        <n-tag v-if="fileName" size="small" type="info">{{ fileName }}</n-tag>
        <span style="font-size:12px;color:#999">{{ t('templates.sclOrPaste') }}</span>
        <n-button size="small" type="primary" :loading="inspecting" :disabled="!content.trim()" @click="doInspect">
          {{ t('templates.sclParsePreview') }}
        </n-button>
      </n-space>

      <n-input v-model:value="content" type="textarea" :rows="5"
               :placeholder="t('templates.sclPastePlaceholder')" />

      <template v-if="inspection">
        <n-alert v-if="!inspection.ieds || !inspection.ieds.length" type="warning" :bordered="false">
          {{ t('templates.sclNoIeds') }}
        </n-alert>
        <template v-else>
          <n-grid :cols="2" :x-gap="12">
            <n-gi>
              <n-form-item :label="t('templates.sclSelectIed')" size="small" :show-feedback="false">
                <n-select v-model:value="selectedIedName" :options="iedOptions" />
              </n-form-item>
            </n-gi>
            <n-gi>
              <div style="font-size:12px;color:#666;line-height:2;text-align:right">
                <n-tag size="small">{{ t('templates.sclIedCount', { n: inspection.ieds.length }) }}</n-tag>
                <span v-if="inspection.header && inspection.header.version" style="margin-left:8px">
                  SCL {{ inspection.header.version }} / {{ inspection.header.revision || '-' }}
                </span>
              </div>
            </n-gi>
          </n-grid>

          <template v-if="selectedIed">
            <n-descriptions bordered :column="4" size="small">
              <n-descriptions-item :label="t('templates.manufacturer')">{{ selectedIed.manufacturer || '-' }}</n-descriptions-item>
              <n-descriptions-item :label="t('templates.model')">{{ selectedIed.model || '-' }}</n-descriptions-item>
              <n-descriptions-item :label="t('templates.sclPoints')">
                <n-tag size="small" type="success">{{ selectedIed.points }}</n-tag>
              </n-descriptions-item>
              <n-descriptions-item :label="t('templates.sclSkipped')">
                <n-tag size="small" :type="selectedIed.skipped ? 'warning' : 'default'">{{ selectedIed.skipped }}</n-tag>
              </n-descriptions-item>
              <n-descriptions-item :label="t('templates.sclLogicalDevices')" :span="2">
                {{ (selectedIed.logical_devices || []).join(', ') || '-' }}
              </n-descriptions-item>
              <n-descriptions-item :label="t('templates.sclLogicalNodes')" :span="2">
                {{ selectedIed.logical_nodes }}
              </n-descriptions-item>
            </n-descriptions>

            <n-alert v-if="skipReasonRows.length" type="warning" :bordered="false">
              <b>{{ t('templates.sclSkipReasons') }}</b>
              <div v-for="r in skipReasonRows" :key="r.reason" style="font-size:12px">{{ r.count }} × {{ r.reason }}</div>
            </n-alert>

            <div>
              <div style="font-size:13px;font-weight:600;margin-bottom:6px">
                {{ t('templates.sclPointPreview') }}
                <span v-if="selectedIed.preview_truncated" style="font-weight:400;color:#999">
                  ({{ t('templates.sclPreviewTruncated', { shown: (selectedIed.preview_points || []).length, total: selectedIed.points }) }})
                </span>
              </div>
              <n-data-table size="small" :columns="pointColumns" :data="selectedIed.preview_points || []"
                            :max-height="260" :row-key="r => r.address" :bordered="false" :scroll-x="860" />
            </div>
          </template>
        </template>
      </template>
    </n-space>
    <template #action>
      <n-space justify="end">
        <n-button @click="close">{{ t('common.cancel') }}</n-button>
        <n-button type="primary" :loading="importing" :disabled="!selectedIed || !selectedIed.points"
                  @click="doImport">
          {{ t('templates.sclImportButton', { n: selectedIed?.points || 0 }) }}
        </n-button>
      </n-space>
    </template>
  </n-modal>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { NModal, NSpace, NAlert, NButton, NInput, NUpload, NSelect, NGrid, NGi,
         NTag, NDescriptions, NDescriptionsItem, NDataTable, NFormItem, useMessage } from 'naive-ui'
import api from '../api.js'
import { useI18n } from '../i18n.js'

const props = defineProps({ show: Boolean })
const emit = defineEmits(['update:show', 'imported'])

const message = useMessage()
const { t } = useI18n()

const fileName = ref('')
const content = ref('')
const inspecting = ref(false)
const importing = ref(false)
const inspection = ref(null)
const selectedIedName = ref(null)

const iedOptions = computed(() => (inspection.value?.ieds || []).map(i => ({
  label: i.description ? `${i.name} — ${i.description} (${i.points})` : `${i.name} (${i.points})`,
  value: i.name,
})))

const selectedIed = computed(() => {
  const ieds = inspection.value?.ieds || []
  return ieds.find(i => i.name === selectedIedName.value) || ieds[0] || null
})

const skipReasonRows = computed(() =>
  Object.entries(selectedIed.value?.skip_reasons || {}).map(([reason, count]) => ({ reason, count }))
)

const pointColumns = computed(() => [
  { title: t('common.name'), key: 'name', width: 190, ellipsis: { tooltip: true } },
  { title: t('common.address'), key: 'address', width: 230, ellipsis: { tooltip: true } },
  { title: t('common.dataType'), key: 'data_type', width: 80 },
  { title: t('common.accessMode'), key: 'access', width: 70 },
  { title: t('common.unit'), key: 'unit', width: 60 },
  { title: t('common.description'), key: 'description', ellipsis: { tooltip: true } },
])

function reset() {
  fileName.value = ''
  content.value = ''
  inspection.value = null
  selectedIedName.value = null
}

watch(() => props.show, (visible) => { if (!visible) reset() })

function handleFileUpload({ file }) {
  const f = file?.file
  if (!f) return
  fileName.value = f.name || 'scl-file'
  const reader = new FileReader()
  reader.onload = () => {
    content.value = String(reader.result || '')
    doInspect()
  }
  reader.onerror = () => message.error(t('templates.sclFileReadFailed'))
  reader.readAsText(f, 'utf-8')
}

async function doInspect() {
  if (!content.value.trim()) return
  inspecting.value = true
  inspection.value = null
  try {
    const res = await api.inspectScl({ scl: content.value, filename: fileName.value })
    inspection.value = res
    const ieds = res?.ieds || []
    if (!ieds.length) { message.warning(t('templates.sclNoIeds')); return }
    selectedIedName.value = ieds[0].name
  } catch (e) {
    message.error(t('templates.sclParseFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally {
    inspecting.value = false
  }
}

async function doImport() {
  if (!selectedIed.value) return
  importing.value = true
  try {
    const res = await api.importSclTemplate({
      scl: content.value,
      ied: selectedIed.value.name,
      filename: fileName.value,
    })
    const tpl = res?.template
    message.success(t('templates.sclImportSuccess', {
      name: tpl?.name || selectedIed.value.name,
      n: tpl?.points?.length ?? selectedIed.value.points,
    }))
    emit('imported', tpl)
    emit('update:show', false)
  } catch (e) {
    message.error(t('templates.sclImportFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally {
    importing.value = false
  }
}

function close() {
  emit('update:show', false)
}
</script>
