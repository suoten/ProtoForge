import axios from 'axios'

const API_TIMEOUT_MS = 30000  // FIXED: named constant for API request timeout
const TOKEN_REFRESH_THRESHOLD_SEC = 300  // FIXED: named constant for token refresh window (5 min)

const enc = encodeURIComponent  // BUG-07: 路径参数统一编码助手

const api = axios.create({
  baseURL: '/api/v1',
  timeout: API_TIMEOUT_MS,
})

api.interceptors.request.use(config => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  // FIXED: 发送语言偏好给后端，使测试报告等API返回对应语言
  const locale = localStorage.getItem('locale') || 'zh'
  config.headers['Accept-Language'] = locale
  return config
})

let isRefreshing = false
let refreshSubscribers = []

function onTokenRefreshed(newToken) {
  refreshSubscribers.forEach(cb => cb(newToken))
  refreshSubscribers = []
}

function isLoginRequest(url) {
  return url && (url.includes('/auth/login') || url.includes('/auth/refresh') || url.includes('/auth/register'))
}

function extractErrorDetail(data) {
  if (!data) return ''
  if (typeof data.detail === 'string') return data.detail
  if (typeof data.message === 'string') return data.message
  if (typeof data.detail === 'object') {
    try { return JSON.stringify(data.detail) } catch { return String(data.detail) }
  }
  if (typeof data === 'string') return data
  try { return JSON.stringify(data) } catch { return String(data) }
}

let _notifyFn = null
let _tFn = null
function _notifyUser(type, key, params) {
  // UX-04: 提示去重节流——并发请求失败时同一 key 3 秒内只弹 1 条，避免错误提示风暴刷屏
  const now = Date.now()
  if (!_notifyUser._last) _notifyUser._last = new Map()
  const last = _notifyUser._last.get(key) || 0
  if (now - last < 3000) return
  _notifyUser._last.set(key, now)
  if (_notifyFn) {
    const msg = _tFn ? _tFn(key, params) : key
    _notifyFn(type, msg)
  }
}
export function setNotifyFunction(fn, tFn) {
  _notifyFn = fn
  _tFn = tFn || null
}

api.interceptors.response.use(
  response => {
    // FIXED: removed silent null→{} replacement that masked API errors
    if (response.data && response.data._persistence_warning) {
      _notifyUser('warning', 'common.persistenceWarning', { detail: response.data._persistence_warning })
      delete response.data._persistence_warning
    }
    if (Array.isArray(response.data)) {
      for (let i = response.data.length - 1; i >= 0; i--) {
        if (response.data[i] && response.data[i]._persistence_warning) {
          _notifyUser('warning', 'common.persistenceWarning', { detail: response.data[i]._persistence_warning })
          delete response.data[i]._persistence_warning
        }
      }
    }
    return response
  },
  async error => {
    const originalRequest = error?.config
    const status = error?.response?.status
    const detail = extractErrorDetail(error?.response?.data)
    // UX-04: 支持 silentError 请求选项——轮询类/后台静默请求可跳过全局 Toast
    const silent = originalRequest && originalRequest.silentError

    if (status === 401 && !originalRequest._retry && !isLoginRequest(originalRequest.url)) {
      const refreshToken = localStorage.getItem('refresh_token')
      if (refreshToken) {
        if (isRefreshing) {
          return new Promise(resolve => {
            refreshSubscribers.push(newToken => {
              if (!newToken) {
                resolve(Promise.reject(error))
                return
              }
              originalRequest.headers.Authorization = `Bearer ${newToken}`
              originalRequest._retry = true
              resolve(api(originalRequest))
            })
          })
        }
        isRefreshing = true
        originalRequest._retry = true
        try {
          const res = await axios.post('/api/v1/auth/refresh', { refresh_token: refreshToken })
          const newToken = res.data?.access_token  // FIXED: 使用可选链防止undefined
          const newRefresh = res.data?.refresh_token
          if (newToken && typeof newToken === 'string') {  // FIXED: 校验token类型
            localStorage.setItem('token', newToken)
            if (newRefresh) localStorage.setItem('refresh_token', newRefresh)
            if (res.data.username) localStorage.setItem('username', res.data.username)
            if (res.data.role) localStorage.setItem('role', res.data.role)
            originalRequest.headers.Authorization = `Bearer ${newToken}`
            onTokenRefreshed(newToken)
            return api(originalRequest)
          }
        } catch (e) {
          console.warn('Token refresh failed:', e.message)
          onTokenRefreshed(null)
        } finally {
          isRefreshing = false
          refreshSubscribers = []
        }
      }
      localStorage.removeItem('token')
      localStorage.removeItem('refresh_token')
      localStorage.removeItem('username')
      localStorage.removeItem('role')
      // UX-04: 会话过期不再整页硬刷新（会把正在编辑的点位/场景草稿全部丢掉）。
      // 改为派发事件，由 App.vue 弹出"重新登录"确认框，用户确认后才跳转登录页。
      if (!silent) _notifyUser('warning', 'common.apiSessionExpired')
      let handled = false
      const onHandled = () => { handled = true }
      window.addEventListener('pf:session-expired-handled', onHandled, { once: true })
      window.dispatchEvent(new CustomEvent('pf:session-expired', { detail: { detail } }))
      setTimeout(() => {
        window.removeEventListener('pf:session-expired-handled', onHandled)
        if (!handled && window.location.pathname !== '/') {
          window.location.href = '/'
        }
      }, 150)
    } else if (status === 403) {
      if (!silent) {
        console.error('Permission denied:', detail)
        _notifyUser('warning', 'common.apiPermissionDenied', { detail: detail || '' })
      }
    } else if (status === 429) {
      if (!silent) {
        const retryAfter = error?.response?.data?.retry_after
        const msg = retryAfter ? 'common.apiRateLimitedWithRetry' : 'common.apiRateLimited'
        const params = retryAfter ? { seconds: retryAfter } : {}
        console.warn('Rate limited:', msg)
        _notifyUser('warning', msg, params)
      }
    } else if (status === 404) {
      if (!silent) {
        console.error('Resource not found:', detail)
        _notifyUser('warning', 'common.apiResourceNotFound', { detail: detail || '' })
      }
    } else if (status === 503) {
      // Service unavailable - show backend friendly error message (e.g. protocol start failure)
      if (!silent) {
        console.warn('Service unavailable:', detail)
        _notifyUser('warning', 'common.apiServiceUnavailable', { detail: detail || '' })
      }
    } else if (status >= 500) {
      if (!silent) {
        console.error('Server error:', detail)
        _notifyUser('error', 'common.apiServerError')
      }
    } else if (!error.response) {
      if (!silent) {
        console.error('Network error: Unable to connect to server')
        _notifyUser('error', 'common.apiNetworkError')
      }
    }
    return Promise.reject(error)
  }
)

const d = (promise) => promise.then(r => r.data)

function normalizeList(data, ...keys) {
  if (Array.isArray(data)) return data
  if (data && typeof data === 'object') {
    for (const k of keys) {
      if (Array.isArray(data[k])) return data[k]
    }
    // FIXED: APIResponse死代码分支清理 — 后端成功响应不包装为APIResponse格式，移除data.code===0分支
    const commonKeys = ['items', 'results', 'records', 'list', 'rows', 'data']  // FIXED: restored 'data' key for wrapped responses
    for (const k of commonKeys) {
      if (Array.isArray(data[k])) return data[k]
    }
  }
  console.error('[API] normalizeList: unexpected response format, keys tried:', keys, 'data:', data)
  return []  // FIXED: return empty array instead of null to prevent .forEach/.map crashes in callers
}

export default {
  login: (username, password) => d(api.post('/auth/login', { username, password })),
  refreshToken: (refresh_token) => d(api.post('/auth/refresh', { refresh_token })),
  register: (username, password) => d(api.post('/auth/register', { username, password })),
  listUsers: () => d(api.get('/auth/users')).then(r => normalizeList(r, 'users')),
  changePassword: (old_password, new_password) => d(api.post('/auth/change-password', { old_password, new_password })),
  adminResetPassword: (username, new_password) => d(api.post(`/auth/admin/reset-password`, { username, new_password })),
  // BUG-07: 路径参数统一 encodeURIComponent，防止含特殊字符的用户名导致 404/路径注入
  adminUnlockUser: (username) => d(api.post(`/auth/admin/unlock/${encodeURIComponent(username)}`)),
  adminUpdateRole: (username, role) => d(api.put(`/auth/users/${encodeURIComponent(username)}/role`, { role })),
  deleteUser: (username) => d(api.delete(`/auth/users/${encodeURIComponent(username)}`)),

  getProtocols: () => d(api.get('/protocols')).then(r => normalizeList(r, 'protocols')),
  getProtocolInfo: () => d(api.get('/protocols/info')).then(r => {
    if (r && Array.isArray(r.protocols)) return r.protocols  // FIXED: removed dead Array.isArray(r) branch
    return []
  }),
  getProtocolConfig: (name) => d(api.get(`/protocols/${enc(name)}/config`)),
  getProtocolDeviceConfig: (name) => d(api.get(`/protocols/${enc(name)}/device-config`)),
  startProtocol: (name, config) => {
    const body = (config && Object.keys(config).length > 0) ? config : undefined  // FIXED: empty object {} now treated as no config
    return d(api.post(`/protocols/${enc(name)}/start`, body))
  },
  stopProtocol: (name) => d(api.post(`/protocols/${enc(name)}/stop`)),
  startAllProtocols: () => d(api.post('/protocols/start-all')),
  stopAllProtocols: () => d(api.post('/protocols/stop-all')),

  // 连接诊断（UX 增强：一键体检"连不上"类问题）
  diagnoseProtocol: (name) => d(api.post(`/diagnostics/protocol/${enc(name)}`)),
  diagnoseOutbound: (host, port) => d(api.post('/diagnostics/outbound', { host, port })),
  listNics: () => d(api.get('/diagnostics/nics')).then(r => r.addresses || []),
  versionCheck: () => d(api.get('/system/version-check')),

  // 一键升级（v1.17.0）：状态机 / 下载 / 应用 / 跳过版本
  updateStatus: () => d(api.get('/system/update/status')),
  updateDownload: (version) => d(api.post('/system/update/download', { version })),
  updateApply: () => d(api.post('/system/update/apply')),
  updateDismiss: (version) => d(api.post('/system/update/dismiss', { version })),

  // 测点调试 Force（临时钉值，引擎重启后失效）
  forcePoint: (deviceId, pointName, value) =>
    d(api.post(`/devices/${enc(deviceId)}/points/${enc(pointName)}/force`, { value })),
  listForcedPoints: (deviceId) => d(api.get(`/devices/${enc(deviceId)}/forces`)).then(r => r.forced_points || {}),

  getDevices: (protocol) => d(api.get('/devices', { params: { protocol } })).then(r => normalizeList(r, 'devices')),
  getDevice: (id) => d(api.get(`/devices/${enc(id)}`)),
  createDevice: (config) => d(api.post('/devices', config)),
  quickCreateDevice: (templateId, name, id, protocolConfig) => d(api.post('/devices/quick-create', { template_id: templateId, name, id, protocol_config: protocolConfig || {} })),
  getDeviceConfig: (id) => d(api.get(`/devices/${enc(id)}/config`)),
  updateDevice: (id, config) => d(api.put(`/devices/${enc(id)}`, config)),
  deleteDevice: (id) => d(api.delete(`/devices/${enc(id)}`)),
  startDevice: (id) => d(api.post(`/devices/${enc(id)}/start`)),
  stopDevice: (id) => d(api.post(`/devices/${enc(id)}/stop`)),
  getDevicePoints: (id) => d(api.get(`/devices/${enc(id)}/points`)).then(r => {
    // FIXED: getDevicePoints丢弃后端返回的protocol_active字段 — 保留完整响应结构
    if (r && typeof r === 'object') {
      const points = normalizeList(r, 'points')
      return { points, protocol_active: r.protocol_active ?? false }
    }
    return { points: [], protocol_active: false }
  }),
  getDeviceConnectionGuide: (id) => d(api.get(`/devices/${enc(id)}/connection-guide`)),
  getResolvedAddresses: (id) => d(api.get(`/devices/${enc(id)}/resolved-addresses`)),
  writeDevicePoint: (id, point, value) => d(api.put(`/devices/${enc(id)}/points/${enc(point)}`, { value })),
resetDevicePoint: (id, point) => d(api.post(`/devices/${enc(id)}/points/${enc(point)}/reset`)),
resetAllDevicePoints: (id) => d(api.post(`/devices/${enc(id)}/points/reset-all`)),
  batchCreateDevices: (configs) => d(api.post('/devices/batch', configs)),
  batchDeleteDevices: (ids) => d(api.post('/devices/batch/delete', { device_ids: ids })),  // FIXED: changed from DELETE to POST
  batchStartDevices: (ids) => d(api.post('/devices/batch/start', { device_ids: ids })),
  batchStopDevices: (ids) => d(api.post('/devices/batch/stop', { device_ids: ids })),

  // CSV import/export
  exportDevicesCSV: (protocol) => api.get('/devices/export-csv', { params: { protocol }, responseType: 'blob' }).then(r => r.data),
  importDevicesCSV: (csvText, protocol = '', autoStart = true) => d(api.post('/devices/import-csv', { csv_text: csvText, protocol, auto_start: autoStart })),
  // v1.7.0: 点表导入（Excel/CSV，厂商地址风格识别 + 冲突预览）
  importPointTable: (payload) => d(api.post('/devices/import-point-table', payload)),
  // v1.13.x: AI 点表解析 / AI 调试排障
  aiExtractPoints: (payload) => d(api.post('/ai/extract-points', payload)),
  aiAnalyzeLogs: (payload) => d(api.post('/ai/analyze-logs', payload)),

  // v1.16.x: 模板市场（社区提交 + 审核）
  contributeTemplate: (payload) => d(api.post('/templates/contribute', payload)),
  listContributions: (status = 'pending') => d(api.get('/templates/contributions', { params: { status } })),

  // Device/Scenario clone
  cloneDevice: (id, params) => d(api.post(`/devices/${enc(id)}/clone`, params || {})),
  cloneScenario: (id, params) => d(api.post(`/scenarios/${enc(id)}/clone`, params || {})),

  // Forward presets
  getForwardPresets: () => d(api.get('/forward/presets')).then(r => normalizeList(r, 'presets')),
  applyForwardPreset: (presetId, params) => d(api.post(`/forward/presets/${enc(presetId)}/apply`, params || {})),

  // Rule chains
  getRuleChains: () => d(api.get('/rule-chains')),
  createRuleChain: (chain) => d(api.post('/rule-chains', chain)),
  getRuleChain: (id) => d(api.get(`/rule-chains/${enc(id)}`)),
  updateRuleChain: (id, chain) => d(api.put(`/rule-chains/${enc(id)}`, chain)),
  deleteRuleChain: (id) => d(api.delete(`/rule-chains/${enc(id)}`)),
  startRuleChain: (id) => d(api.post(`/rule-chains/${enc(id)}/start`)),
  stopRuleChain: (id) => d(api.post(`/rule-chains/${enc(id)}/stop`)),
  getRuleChainTemplates: () => d(api.get('/rule-chains/templates')).then(r => normalizeList(r, 'templates')),

  // 联动模板库（v1.23.0：参数化行业联动，选模板填参数直接生成规则）
  listRuleTemplates: () => d(api.get('/rule-templates')).then(r => normalizeList(r, 'templates')),
  applyRuleTemplate: (body) => d(api.post('/rule-templates/apply', body)),
  createRuleTemplate: (body) => d(api.post('/rule-templates', body)),
  deleteRuleTemplate: (id) => d(api.delete(`/rule-templates/${enc(id)}`)),

  // 设备详情（含状态机、故障、控制回路）
  getDeviceDetail: (id) => d(api.get(`/devices/${enc(id)}/detail`)),

  // 故障注入
  injectDeviceFault: (id, config) => d(api.post(`/devices/${enc(id)}/faults`, config)),
  listDeviceFaults: (id, activeOnly = false) => d(api.get(`/devices/${enc(id)}/faults`, { params: { active_only: activeOnly } })),
  removeDeviceFault: (id, faultId) => d(api.delete(`/devices/${enc(id)}/faults/${enc(faultId)}`)),
  clearDeviceFaults: (id) => d(api.delete(`/devices/${enc(id)}/faults`)),

  // 设备状态机
  triggerStateTransition: (id, event, reason = '') => d(api.post(`/devices/${enc(id)}/state/transition`, { event, reason })),
  getDeviceState: (id) => d(api.get(`/devices/${enc(id)}/state`)),
  getDeviceStateHistory: (id, count = 50) => d(api.get(`/devices/${enc(id)}/state/history`, { params: { count } })),

  // 控制回路
  addControlLoop: (id, config) => d(api.post(`/devices/${enc(id)}/control-loops`, config)),
  removeControlLoop: (id, loopId) => d(api.delete(`/devices/${enc(id)}/control-loops/${enc(loopId)}`)),
  listControlLoops: (id) => d(api.get(`/devices/${enc(id)}/control-loops`)),

  // 网络仿真
  configureNetwork: (profile, enabled = true) => d(api.post('/network/configure', { profile, enabled })),
  getNetworkStatus: () => d(api.get('/network/status')),

  // 故障传播规则
  addFaultPropagationRule: (config) => d(api.post('/faults/propagation/rules', config)),
  listFaultPropagationRules: () => d(api.get('/faults/propagation/rules')),
  removeFaultPropagationRule: (index) => d(api.delete(`/faults/propagation/rules/${enc(index)}`)),

  // 时间序列模式
  addTimeSeriesPattern: (config) => d(api.post('/timeseries/patterns', config)),
  listTimeSeriesPatterns: () => d(api.get('/timeseries/patterns')),
  removeTimeSeriesPattern: (pointName) => d(api.delete(`/timeseries/patterns/${enc(pointName)}`)),

  getTemplates: (protocol) => d(api.get('/templates', { params: { protocol } })).then(r => normalizeList(r, 'templates')),
  getTemplate: (id) => d(api.get(`/templates/${enc(id)}`)),
  createTemplate: (template) => d(api.post('/templates', template)),
  deleteTemplate: (id) => d(api.delete(`/templates/${enc(id)}`)),
  updateTemplate: (id, data) => d(api.put(`/templates/${enc(id)}`, data)),
  searchTemplates: (params) => d(api.get('/templates/search', { params })).then(r => normalizeList(r, 'templates')),
  // IEC 61850 SCL/ICD 导入：解析预览 + 生成模板
  inspectScl: (payload) => d(api.post('/templates/inspect-scl', payload)),
  importSclTemplate: (payload) => d(api.post('/templates/import-scl', payload)),
  listTemplateTags: () => d(api.get('/templates/tags')).then(r => {
    if (r && Array.isArray(r.tags)) return r.tags  // FIXED: removed dead Array.isArray(r) branch
    return []
  }),
  instantiateTemplate: (id, params) => {
    const genId = () => 'dev-' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6)
    if (!params) return d(api.post(`/templates/${enc(id)}/instantiate`, null, { params: { device_id: genId(), device_name: 'Device' } }))
    const { device_id, device_name, protocol_config } = params
    return d(api.post(`/templates/${enc(id)}/instantiate`, protocol_config ? { protocol_config } : null, { params: { device_id: device_id || genId(), device_name: device_name || 'Device' } }))
  },

  getScenarios: () => d(api.get('/scenarios')).then(r => normalizeList(r, 'scenarios')),
  createScenario: (config) => d(api.post('/scenarios', config)),
  getScenario: (id) => d(api.get(`/scenarios/${enc(id)}`)),
  updateScenario: (id, config) => d(api.put(`/scenarios/${enc(id)}`, config)),
  deleteScenario: (id) => d(api.delete(`/scenarios/${enc(id)}`)),
  startScenario: (id) => d(api.post(`/scenarios/${enc(id)}/start`)),
  stopScenario: (id) => d(api.post(`/scenarios/${enc(id)}/stop`)),
  exportScenario: (id) => d(api.get(`/scenarios/${enc(id)}/export`)),
  importScenario: (config) => d(api.post('/scenarios/import', config)),
  getScenarioSnapshot: (id) => d(api.get(`/scenarios/${enc(id)}/snapshot`)),

  getLogs: (params) => d(api.get('/logs', { params })).then(r => normalizeList(r, 'entries')),
  clearLogs: () => d(api.delete('/logs')),

  createTestCase: (data) => d(api.post('/tests/cases', data)),
  listTestCases: (params) => d(api.get('/tests/cases', { params })).then(r => normalizeList(r, 'cases')),
  getTestCase: (id) => d(api.get(`/tests/cases/${enc(id)}`)),
  updateTestCase: (id, data) => d(api.put(`/tests/cases/${enc(id)}`, data)),
  deleteTestCase: (id) => d(api.delete(`/tests/cases/${enc(id)}`)),
  createTestSuite: (data) => d(api.post('/tests/suites', data)),
  listTestSuites: () => d(api.get('/tests/suites')).then(r => normalizeList(r, 'suites')),
  getTestSuite: (id) => d(api.get(`/tests/suites/${enc(id)}`)),
  deleteTestSuite: (id) => d(api.delete(`/tests/suites/${enc(id)}`)),
  runTests: (cases) => d(api.post('/tests/run', { test_cases: cases })),  // FIXED: wrap in object for explicit contract
  runTestCase: (id) => d(api.post(`/tests/run/case/${enc(id)}`)),
  runTestSuite: (id) => d(api.post(`/tests/run/suite/${enc(id)}`)),
  quickTest: (scope, targetId) => d(api.post('/tests/quick-test', null, { params: { scope, target_id: targetId || undefined } })),
  getTestSuggestions: () => d(api.get('/tests/suggestions')).then(r => normalizeList(r, 'suggestions')),
  getTestActionTypes: () => d(api.get('/tests/action-types')).then(r => normalizeList(r, 'action_types')),
  getTestAssertionTypes: () => d(api.get('/tests/assertion-types')).then(r => normalizeList(r, 'assertion_types')),
  listTestReports: () => d(api.get('/tests/reports')).then(r => normalizeList(r, 'reports')),
  getTestReport: (id) => d(api.get(`/tests/reports/${enc(id)}`)),
  getTestReportHtml: (id, token) => {
    const params = token ? { token } : {}  // FIXED: support token query param for browser access
    return api.get(`/tests/reports/${enc(id)}/html`, { params, transformResponse: [r => r] }).then(r => r.data)
  },
  getReportTrend: (params) => d(api.get('/tests/reports/trend', { params })).then(r => normalizeList(r, 'trends')),

  importEdgelite: (config) => d(api.post('/edgelite', config)),
  importPygbsentry: (config) => d(api.post('/edgelite/pygbsentry', config)),
  pushToEdgelite: (deviceId) => d(api.post(`/edgelite/push/${enc(deviceId)}`)),
  removeDeviceFromEdgelite: (deviceId) => d(api.delete(`/edgelite/push/${enc(deviceId)}`)),
  getEdgeliteDeviceStatus: (deviceId) => d(api.get(`/edgelite/status/${enc(deviceId)}`)),
  readEdgeliteDevicePoints: (deviceId) => d(api.get(`/edgelite/points/${enc(deviceId)}`)),
  verifyEdgelitePipeline: (deviceId) => d(api.get(`/edgelite/pipeline/${enc(deviceId)}`)),
  testEdgeliteConnection: (config) => d(api.post('/edgelite/test', config)),

  getIntegrationStatus: () => d(api.get('/integration/status')),
  getIntegrationMetrics: () => d(api.get('/integration/metrics')),
  getIntegrationProtocols: () => d(api.get('/integration/protocols')),
  validateDeviceCompatibility: (data) => d(api.post('/integration/validate', data)),  // FIXED: removed redundant config->driver_config remap, backend handles both
  batchPushDevices: (data) => d(api.post('/integration/batch-push', data)),
  startIntegrationDevice: (deviceId) => d(api.post(`/integration/device/${enc(deviceId)}/start`)),
  stopIntegrationDevice: (deviceId) => d(api.post(`/integration/device/${enc(deviceId)}/stop`)),
  getBackhaulData: (params) => d(api.get('/integration/backhaul-data', { params })),
  getDeviceStatusCache: () => d(api.get('/integration/device-status')),
  getAlarmRules: () => d(api.get('/integration/alarm-rules')).then(r => normalizeList(r, 'rules')),
  addAlarmRule: (data) => d(api.post('/integration/alarm-rules', data)),
  deleteAlarmRule: (ruleId) => d(api.delete(`/integration/alarm-rules/${enc(ruleId)}`)),
  sendIntegrationMessage: (type, payload) => d(api.post('/integration/message', { type, payload })),

  // SEC-05: JWT 不再拼在 URL 查询参数中（会被 Nginx/企业代理访问日志、浏览器
  // 历史、开发者工具录屏完整记录）。改为建连成功后通过首帧 JSON 发送
  // {"token": ...}，后端 _ws_authenticate 原生支持。
  // 注意：用 addEventListener 注册（先于使用方设置的 onopen 执行），确保 token 帧最先到达。
  createDeviceWs: () => {
    try {  // FIXED: 添加try-catch防止WebSocket创建失败崩溃
      const token = localStorage.getItem('token')
      if (!token) { console.warn('No auth token available, WebSocket connection will be rejected by server'); return null }
      const wsProto = window.location.protocol === 'https:' ? 'wss' : 'ws'
      const host = window.location.host
      const url = `${enc(wsProto)}://${enc(host)}/api/v1/ws/devices`
      const ws = new WebSocket(url)
      ws.addEventListener('open', () => ws.send(JSON.stringify({ token })), { once: true })
      return ws
    } catch (e) {
      console.error('Failed to create device WebSocket:', e)
      return null
    }
  },

  createLogWs: () => {
    try {  // FIXED: 添加try-catch防止WebSocket创建失败崩溃
      const token = localStorage.getItem('token')
      if (!token) { console.warn('No auth token available, WebSocket connection will be rejected by server'); return null }
      const wsProto = window.location.protocol === 'https:' ? 'wss' : 'ws'
      const host = window.location.host
      const url = `${wsProto}://${host}/api/v1/ws/logs`
      const ws = new WebSocket(url)
      ws.addEventListener('open', () => ws.send(JSON.stringify({ token })), { once: true })
      return ws
    } catch (e) {
      console.error('Failed to create log WebSocket:', e)
      return null
    }
  },

  ensureValidToken: async () => {
    const token = localStorage.getItem('token')
    if (!token) return false
    try {
      const parts = token.split('.')
      if (parts.length === 3) {
        let payload
        try {
          const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/')
          payload = JSON.parse(decodeURIComponent(atob(base64).split('').map(c =>
            '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2)
          ).join('')))
        } catch {
          console.warn('JWT payload parse failed, treating token as invalid')
          return false
        }
        const exp = payload.exp || 0
        const now = Math.floor(Date.now() / 1000)
        if (exp - now < TOKEN_REFRESH_THRESHOLD_SEC) {  // FIXED: use named constant
          const refreshToken = localStorage.getItem('refresh_token')
          if (refreshToken) {
            const res = await axios.post('/api/v1/auth/refresh', { refresh_token: refreshToken })
            if (res.data.access_token) {
              localStorage.setItem('token', res.data.access_token)
              if (res.data.refresh_token) localStorage.setItem('refresh_token', res.data.refresh_token)
              if (res.data.username) localStorage.setItem('username', res.data.username)
              if (res.data.role) localStorage.setItem('role', res.data.role)
              return true
            }
          }
          return false
        }
      }
      return true
    } catch {
      console.warn('Token validation failed, treating as invalid')
      return false
    }
  },

  listForwardTargets: () => d(api.get('/forward/targets')).then(r => normalizeList(r, 'targets')),
  addForwardTarget: (config) => d(api.post('/forward/targets', config)),
  removeForwardTarget: (name) => d(api.delete(`/forward/targets/${enc(name)}`)),
  startForward: () => d(api.post('/forward/start')),
  stopForward: () => d(api.post('/forward/stop')),
  getForwardStats: () => d(api.get('/forward/stats')),

  startRecording: (config) => d(api.post('/recorder/start', config)),
  stopRecording: () => d(api.post('/recorder/stop')),
  listRecordings: () => d(api.get('/recorder/recordings')).then(r => normalizeList(r, 'recordings')),
  getRecording: (id) => d(api.get(`/recorder/recordings/${enc(id)}`)),
  deleteRecording: (id) => d(api.delete(`/recorder/recordings/${enc(id)}`)),
  replayRecording: (id, config) => d(api.post(`/recorder/recordings/${enc(id)}/replay`, config)),
  exportRecording: (id) => d(api.get(`/recorder/recordings/${enc(id)}/export`)),
  getRecorderStats: () => d(api.get('/recorder/stats')),

  listWebhooks: () => d(api.get('/webhooks')).then(r => normalizeList(r, 'webhooks')),
  addWebhook: (config) => d(api.post('/webhooks', config)),
  updateWebhook: (id, config) => d(api.put(`/webhooks/${enc(id)}`, config)),
  deleteWebhook: (id) => d(api.delete(`/webhooks/${enc(id)}`)),
  testWebhook: (id) => d(api.post(`/webhooks/${enc(id)}/test`)),
  getWebhookStats: () => d(api.get('/webhooks/stats')),

  setupDemo: () => d(api.post('/setup/demo')),
  getSetupStatus: () => d(api.get('/setup/status')),

  getSettings: () => d(api.get('/settings')),
  updateSettings: (updates) => d(api.put('/settings', updates)),

  queryAuditLog: (params) => d(api.get('/audit', { params })),
  getAuditStats: () => d(api.get('/audit/stats')),
  // UX-06: 移除 deleteAuditEntry/clearAuditLog——审计日志只增不删（防篡改合规），后端已不提供删除端点

  exportBackup: () => api.get('/backup', { responseType: 'blob' }).then(r => {
    const disposition = r.headers['content-disposition']
    let filename = 'protoforge-backup.json'
    if (disposition) {
      const match = disposition.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/)
      if (match && match[1]) filename = match[1].replace(/['"]/g, '')
    }
    const url = URL.createObjectURL(r.data)
    try {  // FIXED: DOM operations wrapped in try-finally to ensure URL.revokeObjectURL always runs
      const a = document.createElement('a')
      a.href = url; a.download = filename; document.body.appendChild(a); a.click()
      document.body.removeChild(a)
    } finally {
      URL.revokeObjectURL(url)
    }
    return { downloaded: true, filename }
  }),
  importBackup: (backup) => d(api.post('/backup/restore', backup)),  // FIXED: renamed param from 'data' to 'backup' for clarity

  getHealth: () => api.get('/health').then(r => r.data).catch(() => null),

  // ── Test Plans ──────────────────────────────────────────────────
  createTestPlan: (data) => d(api.post('/test-plans', data)),
  listTestPlans: (params) => d(api.get('/test-plans', { params })).then(r => normalizeList(r, 'plans')),
  getTestPlan: (id) => d(api.get(`/test-plans/${enc(id)}`)),
  updateTestPlan: (id, data) => d(api.put(`/test-plans/${enc(id)}`, data)),
  deleteTestPlan: (id) => d(api.delete(`/test-plans/${enc(id)}`)),
  cloneTestPlan: (id, data) => d(api.post(`/test-plans/${enc(id)}/clone`, data)),
  runTestPlan: (id, data) => d(api.post(`/test-plans/${enc(id)}/run`, data || {})),
  abortTestRun: (runId) => d(api.post(`/test-runs/${enc(runId)}/abort`)),
  listPlanRuns: (planId, limit) => d(api.get(`/test-plans/${enc(planId)}/runs`, { params: { limit } })).then(r => normalizeList(r, 'runs')),
  getTestRun: (runId) => d(api.get(`/test-runs/${enc(runId)}`)),
  getTestRunReport: (runId, format) => d(api.get(`/test-runs/${enc(runId)}/report`, { params: { format } })),

  // ── Compliance ──────────────────────────────────────────────────
  listComplianceProtocols: () => d(api.get('/compliance/protocols')).then(r => normalizeList(r, 'protocols')),
  getComplianceRules: (protocol) => d(api.get(`/compliance/rules/${enc(protocol)}`)),
  runComplianceCheck: (data) => d(api.post('/compliance/check', data)),
  listComplianceReports: (params) => d(api.get('/compliance/reports', { params })).then(r => normalizeList(r, 'reports')),
  getComplianceReport: (id) => d(api.get(`/compliance/reports/${enc(id)}`)),
}
