<template>
  <div>
    <n-h2 style="margin-bottom: 4px">{{ t('settings.title') }}</n-h2>
    <n-text depth="3" style="font-size: 13px">{{ t('settings.subtitle') }}</n-text>

    <n-tabs type="line" animated style="margin-top: 20px">
      <n-tab-pane name="general" :tab="t('settings.general')">
        <n-spin :show="settingsLoading">
          <n-form label-placement="left" label-width="140" style="max-width: 600px; margin-top: 16px">
            <n-form-item :label="t('settings.servicePort')">
              <n-input-number v-model:value="form.port" :min="1" :max="65535" style="width: 200px" />
            </n-form-item>
            <n-form-item :label="t('settings.logLevel')">
              <n-select v-model:value="form.log_level" :options="logLevelOptions" :placeholder="t('common.selectPlaceholder')" style="width: 200px" />
            </n-form-item>
            <n-form-item :label="t('settings.tickInterval')">
              <n-input-number v-model:value="form.tick_interval" :min="0.05" :max="60" :step="0.1" style="width: 200px">
                <template #suffix>{{ t('settings.tickIntervalUnit') }}</template>
              </n-input-number>
              <n-text depth="3" style="font-size: 12px; margin-left: 12px">{{ t('settings.tickIntervalHint') }}</n-text>
            </n-form-item>
            <n-form-item :label="t('settings.corsOrigin')">
              <n-input v-model:value="form.cors_origins" :placeholder="t('settings.corsPlaceholder')" />
            </n-form-item>
            <n-form-item :label="t('settings.demoMode')">
              <n-switch v-model:value="form.demo_mode" />
            </n-form-item>
            <n-form-item>
              <n-space>
                <n-button type="primary" :loading="saveLoading" @click="saveSettings">{{ t('settings.saveSettings') }}</n-button>
              </n-space>
            </n-form-item>
          </n-form>
        </n-spin>
      </n-tab-pane>

      <n-tab-pane name="integration" :tab="t('settings.integrationConfig')">
        <n-spin :show="settingsLoading">
          <n-form label-placement="left" label-width="140" style="max-width: 600px; margin-top: 16px">
            <n-form-item :label="t('settings.edgeliteUrl')">
              <n-input v-model:value="form.edgelite_url" placeholder="http://edgelite:8080" />
            </n-form-item>
            <n-form-item :label="t('settings.edgeliteUsername')">
              <n-input v-model:value="form.edgelite_username" />
            </n-form-item>
            <n-form-item :label="t('settings.edgelitePassword')">
              <n-input v-model:value="form.edgelite_password" type="password" show-password-on="click" :placeholder="form.edgelite_password ? PASSWORD_MASK : ''" />
            </n-form-item>
            <n-form-item>
              <n-space>
                <n-button type="primary" :loading="saveLoading" @click="saveSettings">{{ t('settings.saveSettings') }}</n-button>
                <n-button :loading="testEdgeLiteLoading" @click="testEdgeLiteConnection">{{ t('settings.testConnection') }}</n-button>
              </n-space>
            </n-form-item>
            <n-alert v-if="testEdgeLiteResult" :type="testEdgeLiteResult.ok ? 'success' : 'error'" :bordered="false" style="margin-bottom:12px">
              <template v-if="testEdgeLiteResult.ok">
                {{ t('settings.testConnectionSuccess', { version: testEdgeLiteResult.version || t('common.unknown'), devices: testEdgeLiteResult.devices || 0 }) }}
              </template>
              <template v-else>
                {{ t('settings.testConnectionFailed', { error: testEdgeLiteResult.error }) }}
              </template>
            </n-alert>
          </n-form>
          <n-divider style="max-width: 600px" />
          <n-form label-placement="left" label-width="140" style="max-width: 600px">
            <n-form-item :label="t('settings.influxdbUrl')">
              <n-input v-model:value="form.influxdb_url" placeholder="http://influxdb:8086" />
            </n-form-item>
            <n-form-item :label="t('settings.influxdbToken')">
              <n-input v-model:value="form.influxdb_token" type="password" show-password-on="click" :placeholder="form.influxdb_token ? PASSWORD_MASK : ''" />
            </n-form-item>
            <n-form-item :label="t('settings.influxdbOrg')">
              <n-input v-model:value="form.influxdb_org" />
            </n-form-item>
            <n-form-item :label="t('settings.influxdbBucket')">
              <n-input v-model:value="form.influxdb_bucket" />
            </n-form-item>
            <n-form-item :label="t('settings.publicHost')">
              <n-input v-model:value="form.protoforge_public_host" :placeholder="t('settings.publicHostPlaceholder')" />
            </n-form-item>
            <n-form-item>
              <n-button type="primary" :loading="saveLoading" @click="saveSettings">{{ t('settings.saveSettings') }}</n-button>
            </n-form-item>
          </n-form>
        </n-spin>
      </n-tab-pane>

      <n-tab-pane name="ports" :tab="t('settings.protocolPort')">
        <n-spin :show="settingsLoading">
          <n-form label-placement="left" label-width="140" style="max-width: 600px; margin-top: 16px">
            <n-form-item v-for="(port, key) in form.protocol_ports" :key="key" :label="getProtocolLabel(key)">
              <n-input v-if="key === 'modbus_rtu'" v-model:value="form.protocol_ports[key]" />
              <n-input-number v-else v-model:value="form.protocol_ports[key]" :min="1" :max="65535" style="width: 200px" />
            </n-form-item>
            <n-form-item>
              <n-button type="primary" :loading="saveLoading" @click="saveSettings">{{ t('settings.saveSettings') }}</n-button>
            </n-form-item>
          </n-form>
        </n-spin>
      </n-tab-pane>

      <n-tab-pane name="users" :tab="t('settings.userManagement')">
        <n-space style="margin: 16px 0">
          <n-button type="primary" @click="openAddUser">{{ t('settings.addUser') }}</n-button>
          <n-button @click="openChangePassword">{{ t('common.changePassword') }}</n-button>
        </n-space>
        <n-data-table :columns="userColumns" :data="users" :bordered="false" size="small" />
      </n-tab-pane>

      <n-tab-pane name="demo" :tab="t('settings.demoData')">
        <n-spin :show="setupLoading">
          <n-space vertical style="margin-top: 16px">
            <n-card size="small">
              <n-space align="center" justify="space-between">
                <div>
                  <n-text strong>{{ t('settings.systemStatus') }}</n-text>
                  <n-text depth="3" style="margin-left: 8px">{{ t('settings.deviceCount') }}: {{ setupStatus.device_count || 0 }} | {{ t('settings.scenarioCount') }}: {{ setupStatus.scenario_count || 0 }} | {{ t('settings.runningProtocols') }}: {{ setupStatus.protocols_running || 0 }} | {{ t('settings.templatesAvailable') }}: {{ setupStatus.templates_available || 0 }}</n-text>
                </div>
                <n-tag :type="setupStatus.initialized ? 'success' : 'warning'" size="small">
                  {{ setupStatus.initialized ? t('settings.initialized') : t('settings.notInitialized') }}
                </n-tag>
              </n-space>
            </n-card>
            <n-card size="small" :title="t('settings.demoData')">
              <n-text depth="3">{{ t('settings.demoDataDesc') }}</n-text>
              <template #action>
                <n-button type="primary" :loading="demoLoading" @click="setupDemo" :disabled="setupStatus.demo_initialized">
                  {{ setupStatus.demo_initialized ? t('settings.demoCreated') : t('settings.createDemoData') }}
                </n-button>
              </template>
            </n-card>
          </n-space>
        </n-spin>
      </n-tab-pane>

      <n-tab-pane name="enterprise" :tab="t('settings.enterprise')">
        <n-card style="max-width: 680px; margin-top: 16px">
          <template #header>
            <n-space align="center">
              <span>🏢 {{ t('settings.enterpriseService') }}</span>
            </n-space>
          </template>
          <n-space vertical size="large">
            <n-alert type="info" :bordered="false">
              {{ t('settings.enterpriseDesc') }}
            </n-alert>
            <n-table :bordered="false" :single-line="false" size="small">
              <thead>
                <tr>
                  <th style="width: 30%">{{ t('settings.serviceItem') }}</th>
                  <th>{{ t('settings.serviceDesc') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>🔧 {{ t('settings.svcProtocolDebug') }}</td>
                  <td>{{ t('settings.svcProtocolDebugDesc') }}</td>
                </tr>
                <tr>
                  <td>🎨 {{ t('settings.svcCustomProtocol') }}</td>
                  <td>{{ t('settings.svcCustomProtocolDesc') }}</td>
                </tr>
                <tr>
                  <td>🚀 {{ t('settings.svcDeploy') }}</td>
                  <td>{{ t('settings.svcDeployDesc') }}</td>
                </tr>
                <tr>
                  <td>📊 {{ t('settings.svcEnterpriseLicense') }}</td>
                  <td>{{ t('settings.svcEnterpriseLicenseDesc') }}</td>
                </tr>
                <tr>
                  <td>🎓 {{ t('settings.svcTraining') }}</td>
                  <td>{{ t('settings.svcTrainingDesc') }}</td>
                </tr>
              </tbody>
            </n-table>
            <n-space justify="center">
              <n-button type="primary" size="large" @click="contactEnterprise">
                💬 {{ t('settings.contactUs') }}
              </n-button>
            </n-space>
          </n-space>
        </n-card>
      </n-tab-pane>

      <n-tab-pane name="about" :tab="t('settings.about')">
        <n-card style="max-width: 680px; margin-top: 16px">
          <template #header>
            <span>ℹ️ {{ t('settings.about') }}</span>
          </template>
          <n-space vertical size="large">
            <n-descriptions :column="1" bordered size="small">
              <n-descriptions-item :label="t('settings.version')">
                <n-space align="center" size="small">
                  <n-tag type="success" size="small">v{{ appVersion || '…' }}</n-tag>
                  <n-button v-if="updateCheck && updateCheck.update_available" size="tiny" @click="copyUpgradeCmdSettings">{{ t('settings.updateAvailableShort', { latest: updateCheck.latest }) }}</n-button>
                  <n-text v-else-if="updateCheck && updateCheck.check_failed" depth="3" style="font-size:12px">{{ t('settings.updateCheckFailed') }}</n-text>
                </n-space>
                <div v-if="updateCheck && updateCheck.update_available && updateCheck.notes" style="margin-top:8px;white-space:pre-wrap;font-size:12px;max-height:160px;overflow:auto;background:rgba(128,128,128,0.08);padding:8px;border-radius:6px">{{ updateCheck.notes }}</div>
              </n-descriptions-item>
              <n-descriptions-item :label="t('settings.projectHome')">
                <n-space vertical size="small">
                  <n-button text tag="a" href="https://github.com/suoten/ProtoForge" target="_blank" type="primary">GitHub: suoten/ProtoForge</n-button>
                  <n-button text tag="a" href="https://gitee.com/suoten/ProtoForge" target="_blank" type="primary">Gitee: suoten/ProtoForge</n-button>
                </n-space>
              </n-descriptions-item>
            </n-descriptions>
            <n-alert type="success" :bordered="false">
              {{ t('settings.freeNotice') }}
            </n-alert>
            <n-alert type="info" :bordered="false">
              {{ t('settings.starHint') }}
            </n-alert>
          </n-space>
        </n-card>
      </n-tab-pane>
    </n-tabs>

    <n-modal v-model:show="showAddUser" :title="t('settings.addUserTitle')" preset="card" style="width:min(420px, 90vw)" :mask-closable="false">
      <n-form ref="addUserFormRef" :model="newUser" :rules="addUserRules">
        <n-form-item :label="t('common.username')" path="username">
          <n-input v-model:value="newUser.username" :placeholder="t('common.username')" />
        </n-form-item>
        <n-form-item :label="t('common.passwordPolicy')" path="password">
          <n-input v-model:value="newUser.password" type="password" :placeholder="t('common.passwordPolicy')" show-password-on="click" />
        </n-form-item>
        <n-form-item :label="t('common.role')" path="role">
          <n-select v-model:value="newUser.role" :options="roleOptions" :placeholder="t('common.role')" />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="showAddUser = false">{{ t('common.cancel') }}</n-button>
          <n-button type="primary" :loading="addUserLoading" @click="handleAddUser">{{ t('common.create') }}</n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal v-model:show="showResetPassword" :title="t('settings.resetPasswordTitle')" preset="card" style="width:min(420px, 90vw)" :mask-closable="false">
      <n-form ref="resetFormRef" :model="resetTarget" :rules="resetRules">
        <n-form-item>
          <n-text>{{ t('settings.setPasswordFor', { username: resetTarget.username }) }}</n-text>
        </n-form-item>
        <n-form-item path="new_password">
          <n-input v-model:value="resetTarget.new_password" type="password" :placeholder="t('common.passwordPolicy')" show-password-on="click" />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="showResetPassword = false">{{ t('common.cancel') }}</n-button>
          <n-button type="primary" :loading="resetLoading" @click="handleResetPassword">{{ t('common.confirm') }}</n-button>
        </n-space>
      </template>
    </n-modal>

    <ChangePasswordModal v-model:show="showChangePassword" />
  </div>
</template>

<script setup>
import { ref, computed, h, onMounted } from 'vue'
import { fetchAppVersion } from '../version.js'
import { NButton, NSpace, NTag, NPopconfirm, NSelect, NForm, NFormItem, useMessage, useDialog, NAlert, NCard, NDataTable, NDescriptions, NDescriptionsItem, NDivider, NH2, NInput, NInputNumber, NModal, NSpin, NSwitch, NTabPane, NTable, NTabs, NText } from 'naive-ui'
import api from '../api.js'
import { useI18n } from '../i18n.js'
import { getProtocolLabel, PASSWORD_MASK } from '../constants.js'
import { validatePassword } from '../utils.js'
import ChangePasswordModal from '../components/ChangePasswordModal.vue'

const message = useMessage()
const { t } = useI18n()
const dialog = useDialog()

const settingsLoading = ref(false)
const saveLoading = ref(false)
const setupLoading = ref(false)
const demoLoading = ref(false)
// FIXED: "关于"页展示程序版本号 —— 群公告让用户提供版本号，但界面上无处可查
const appVersion = ref('')
// 更新检查（UX）：新版本提示 + Release Notes
const updateCheck = ref(null)
function copyUpgradeCmdSettings() {
  const cmd = updateCheck.value?.upgrade_command || 'docker pull suoten/protoforge:latest'
  navigator.clipboard?.writeText(cmd).then(
    () => message.success(t('common.copied')),
    () => message.info(cmd),
  )
}
const addUserLoading = ref(false)
const resetLoading = ref(false)
const testEdgeLiteLoading = ref(false)
const testEdgeLiteResult = ref(null)

const form = ref({
  port: 8000,
  log_level: 'info',
  cors_origins: '*',
  demo_mode: false,
  tick_interval: 1.0,
  edgelite_url: '',
  edgelite_username: '',  // FIXED: removed hardcoded 'admin' default
  edgelite_password: '',
  influxdb_url: '',
  influxdb_token: '',
  influxdb_org: 'default',
  influxdb_bucket: 'protoforge',
  protoforge_public_host: '',
  protocol_ports: {},
})

const logLevelOptions = [
  { label: 'DEBUG', value: 'debug' },
  { label: 'INFO', value: 'info' },
  { label: 'WARNING', value: 'warning' },
  { label: 'ERROR', value: 'error' },
  { label: 'CRITICAL', value: 'critical' },
]

const roleOptions = computed(() => [
  { label: t('settings.admin'), value: 'admin' },
  { label: t('settings.operator'), value: 'operator' },
  { label: t('settings.user'), value: 'user' },
  { label: t('settings.viewer'), value: 'viewer' },
])

const users = ref([])
const setupStatus = ref({})
const showAddUser = ref(false)
const showResetPassword = ref(false)
const showChangePassword = ref(false)
const newUser = ref({ username: '', password: '', role: 'user' })
const resetTarget = ref({ username: '', new_password: '' })
const addUserFormRef = ref(null)
const resetFormRef = ref(null)
const addUserRules = computed(() => ({
  username: [{ required: true, message: t('settings.usernameRequired'), trigger: 'blur' }],
  password: [{ required: true, message: t('settings.passwordRequired'), trigger: 'blur' }],
  role: [{ required: true, message: t('settings.roleRequired'), trigger: 'change' }],
}))
const resetRules = computed(() => ({
  new_password: [{ required: true, message: t('settings.passwordRequired'), trigger: 'blur' }],
}))

const userColumns = computed(() => [
  { title: t('common.username'), key: 'username', width: 150 },
  {
    title: t('common.role'), key: 'role', width: 120,
    render: (row) => {
      const roleMap = { admin: t('settings.admin'), operator: t('settings.operator'), user: t('settings.user'), viewer: t('settings.viewer') }
      return h(NTag, { size: 'small', type: row.role === 'admin' ? 'error' : row.role === 'operator' ? 'warning' : 'info', bordered: false }, () => roleMap[row.role] || row.role)
    },
  },
  {
    title: t('common.status'), key: 'locked', width: 100,
    render: (row) => row.locked ? h(NTag, { size: 'small', type: 'error', bordered: false }, () => t('common.locked')) : h(NTag, { size: 'small', type: 'success', bordered: false }, () => t('common.normal')),
  },
  {
    title: t('common.action'), key: 'actions', width: 320,
    render: (row) => h(NSpace, { size: 4 }, () => [
      h(NButton, { size: 'tiny', tertiary: true, onClick: () => openResetPassword(row) }, () => t('common.resetPassword')),
      row.locked ? h(NButton, { size: 'tiny', type: 'warning', secondary: true, onClick: () => unlockUser(row) }, () => t('common.unlock')) : null,
      h(NSelect, {
        size: 'tiny',
        value: row.role,
        options: roleOptions.value,
        style: 'width: 100px',
        onUpdateValue: (val) => changeRole(row, val),
      }),
      row.username !== 'admin' ? h(NPopconfirm, { onPositiveClick: () => deleteUser(row) }, {
        trigger: () => h(NButton, { size: 'tiny', type: 'error', secondary: true }, () => t('common.delete')),
        default: () => t('settings.confirmDeleteUser', { username: row.username }),
      }) : null,
    ]),
  },
])

async function loadSettings() {
  settingsLoading.value = true
  try {
    const data = await api.getSettings()
    form.value = {
      port: data.port || 8000,
      log_level: data.log_level || 'info',
      cors_origins: data.cors_origins || '*',
      demo_mode: data.demo_mode || false,
      tick_interval: data.tick_interval ?? 1.0,
      edgelite_url: data.edgelite_url || '',
      edgelite_username: data.edgelite_username || '',  // FIXED: removed hardcoded 'admin' fallback
      edgelite_password: data.edgelite_password || '',
      influxdb_url: data.influxdb_url || '',
      influxdb_token: data.influxdb_token || '',
      influxdb_org: data.influxdb_org || 'default',
      influxdb_bucket: data.influxdb_bucket || 'protoforge',
      protoforge_public_host: data.protoforge_public_host || '',
      protocol_ports: data.protocol_ports || {},
    }
  } catch (e) {
    message.error(t('settings.loadSettingsFailed') + ': ' + (e.response?.data?.message || e.response?.data?.detail || e.message))
  } finally {
    settingsLoading.value = false
  }
}

async function saveSettings() {
  saveLoading.value = true
  try {
    const updates = { ...form.value }
    if (updates.edgelite_password === PASSWORD_MASK) delete updates.edgelite_password
    if (updates.influxdb_token === PASSWORD_MASK) delete updates.influxdb_token
    const res = await api.updateSettings(updates)
    message.success(t('settings.settingsSaved'))
    // FIXED(v1.4.1): 协议端口变更需重启对应协议服务才生效，明确提示避免"改了没反应"
    const changed = res?.changed || {}
    if (changed.tick_interval !== undefined) {
      message.info(t('settings.tickIntervalApplied', { value: changed.tick_interval }), { duration: 6000 })
    }
    const portProtocols = Object.keys(changed).filter(k => k.endsWith('_port'))
    if (portProtocols.length) {
      const names = portProtocols.map(k => getProtocolLabel(k.slice(0, -5))).join(', ')
      message.info(t('settings.portSaveRestartHint', { ports: names }), { duration: 6000 })
    }
  } catch (e) {
    message.error(t('common.saveFailed') + ': ' + (e.response?.data?.message || e.response?.data?.detail || e.message))
  } finally {
    saveLoading.value = false
  }
}

async function testEdgeLiteConnection() {
  if (!form.value.edgelite_url) {
    message.warning(t('settings.edgeliteUrlRequired'))
    return
  }
  testEdgeLiteLoading.value = true
  testEdgeLiteResult.value = null
  try {
    const testPayload = {
      url: form.value.edgelite_url,
      username: form.value.edgelite_username || '',
    }
    if (form.value.edgelite_password && form.value.edgelite_password !== PASSWORD_MASK) {
      testPayload.password = form.value.edgelite_password
    }
    const res = await api.testEdgeliteConnection(testPayload)
    testEdgeLiteResult.value = res
    // 测试成功后自动保存配置
    if (res.ok) {
      try {
        const syncPayload = {
          edgelite_url: form.value.edgelite_url,
          edgelite_username: form.value.edgelite_username || '',
        }
        if (form.value.edgelite_password && form.value.edgelite_password !== PASSWORD_MASK) {
          syncPayload.edgelite_password = form.value.edgelite_password
        }
        await api.updateSettings(syncPayload)
        message.success(t('settings.settingsSaved'))
      } catch (e) {
        message.warning(t('integration.configSyncFailed'))
      }
    }
  } catch (e) {
    testEdgeLiteResult.value = { ok: false, error: e.response?.data?.message || e.response?.data?.detail || e.message }
  } finally {
    testEdgeLiteLoading.value = false
  }
}

async function loadUsers() {
  try {
    const data = await api.listUsers()
    users.value = Array.isArray(data) ? data : []
  } catch (e) {
    message.error(t('settings.loadUsersFailed') + ': ' + (e.response?.data?.message || e.response?.data?.detail || e.message))
  }
}

async function loadSetupStatus() {
  setupLoading.value = true
  try {
    setupStatus.value = await api.getSetupStatus()
  } catch (e) {
    message.warning(t('settings.loadStatusFailed'))
  } finally {
    setupLoading.value = false
  }
}

function openAddUser() {
  newUser.value = { username: '', password: '', role: 'user' }
  showAddUser.value = true
}

async function handleAddUser() {
  try { await addUserFormRef.value?.validate() } catch { return }
  const pwd = newUser.value.password
  const pwCheck = validatePassword(pwd)
  if (!pwCheck.valid) {
    message.warning(t('settings.passwordPolicy'))
    return
  }
  addUserLoading.value = true
  try {
    await api.register(newUser.value.username, newUser.value.password)
    if (newUser.value.role !== 'user') {
      try {
        await api.adminUpdateRole(newUser.value.username, newUser.value.role)
      } catch (roleErr) {
        try { await api.deleteUser(newUser.value.username) } catch { /* best effort cleanup */ }
        message.error(t('settings.updateRoleFailed') + ': ' + (roleErr.response?.data?.message || roleErr.response?.data?.detail || roleErr.message))
        await loadUsers()
        return
      }
    }
    message.success(t('settings.userCreated'))
    showAddUser.value = false
    await loadUsers()
  } catch (e) {
    message.error(t('common.createFailed') + ': ' + (e.response?.data?.message || e.response?.data?.detail || e.message))
  } finally {
    addUserLoading.value = false
  }
}

function openResetPassword(row) {
  resetTarget.value = { username: row.username, new_password: '' }
  showResetPassword.value = true
}

async function handleResetPassword() {
  try { await resetFormRef.value?.validate() } catch { return }
  const pwd = resetTarget.value.new_password
  const pwCheck = validatePassword(pwd)
  if (!pwCheck.valid) {
    message.warning(t('settings.passwordPolicy'))
    return
  }
  resetLoading.value = true
  try {
    await api.adminResetPassword(resetTarget.value.username, resetTarget.value.new_password)
    message.success(t('settings.passwordReset'))
    showResetPassword.value = false
  } catch (e) {
    message.error(t('common.operationFailed') + ': ' + (e.response?.data?.message || e.response?.data?.detail || e.message))
  } finally {
    resetLoading.value = false
  }
}

async function unlockUser(row) {
  dialog.info({
    title: t('settings.confirmUnlock'),
    content: t('settings.confirmUnlockDesc', { name: row.username }),
    positiveText: t('common.confirm'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      try {
        await api.adminUnlockUser(row.username)
        message.success(t('settings.userUnlocked'))
        await loadUsers()
      } catch (e) {
        message.error(t('common.operationFailed') + ': ' + (e.response?.data?.message || e.response?.data?.detail || e.message))
      }
    }
  })
}

async function changeRole(row, newRole) {
  dialog.warning({
    title: t('settings.confirmChangeRole'),
    content: t('settings.confirmChangeRoleDesc', { username: row.username, oldRole: row.role, newRole }),
    positiveText: t('common.confirm'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      try {
        await api.adminUpdateRole(row.username, newRole)
        message.success(t('settings.roleUpdated'))
        await loadUsers()
      } catch (e) {
        message.error(t('settings.updateRoleFailed') + ': ' + (e.response?.data?.message || e.response?.data?.detail || e.message))
        await loadUsers()
      }
    },
    onNegativeClick: () => { loadUsers() },
  })
}

async function deleteUser(row) {
  try {
    await api.deleteUser(row.username)
    message.success(t('settings.userDeleted'))
    await loadUsers()
  } catch (e) {
    message.error(t('common.deleteFailed') + ': ' + (e.response?.data?.message || e.response?.data?.detail || e.message))
  }
}

function openChangePassword() {
  showChangePassword.value = true
}

function contactEnterprise() {
  window.open('https://qm.qq.com/cgi-bin/qm/qr?k=8jGiq7UgneoOCuc5SV-FOFsb49mlmEhK', '_blank')
}

async function setupDemo() {
  dialog.warning({
    title: t('settings.confirmDemo'),
    content: t('settings.confirmDemoDesc'),
    positiveText: t('common.create'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      demoLoading.value = true
      try {
        const res = await api.setupDemo()
        message.success(t('settings.demoCreateSuccess', { devices: res.device_count || 0, scenarios: res.scenario_count || 0 }))
        await loadSetupStatus()
      } catch (e) {
        message.error(t('settings.demoCreateFailed') + ': ' + (e.response?.data?.message || e.response?.data?.detail || e.message))
      } finally {
        demoLoading.value = false
      }
    }
  })
}

onMounted(async () => {  // FIXED: made async and added try-catch for await calls
  try { await loadSettings() } catch (e) { message.error(t('settings.loadSettingsFailed') + ': ' + e.message) }
  try { await loadUsers() } catch (e) { message.error(t('settings.loadUsersFailed') + ': ' + e.message) }
  try { await loadSetupStatus() } catch (e) { message.error(t('settings.loadStatusFailed') + ': ' + e.message) }
  // 版本号：全局缓存，没有再拉健康检查
  try {
    appVersion.value = await fetchAppVersion()
    // 更新检查（静默失败）
    api.versionCheck().then(d => { if (d) updateCheck.value = d }).catch(() => {})
  } catch { /* 版本号获取失败不影响设置页 */ }
})
</script>
