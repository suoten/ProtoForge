<template>
  <div class="login-container">
    <div class="login-card">
      <div class="login-header">
        <svg viewBox="0 0 512 512" width="48" height="48">
          <defs><linearGradient id="loginLogoBg" x1="0%" y1="0%" x2="100%" y2="100%"><stop offset="0%" stop-color="rgba(255,255,255,0.3)"/><stop offset="100%" stop-color="rgba(255,255,255,0.1)"/></linearGradient></defs>
          <rect width="512" height="512" rx="96" fill="url(#loginLogoBg)"/>
          <g transform="translate(256,256)" fill="none" stroke="white" stroke-width="12">
            <polygon points="0,-130 112.6,-65 112.6,65 0,130 -112.6,65 -112.6,-65" opacity="0.3"/>
            <polygon points="0,-85 73.6,-42.5 73.6,42.5 0,85 -73.6,42.5 -73.6,-42.5" opacity="0.5"/>
          </g>
          <g transform="translate(256,256)">
            <circle r="24" fill="white" opacity="0.9"/>
            <circle r="14" fill="#fbbf24"/>
          </g>
        </svg>
        <h1 style="color:white;font-size:24px;font-weight:700;margin:0;letter-spacing:-0.5px">ProtoForge</h1>
        <p style="color:rgba(255,255,255,0.7);font-size:13px;margin:4px 0 0">{{ t('login.subtitle') }}</p>
      </div>
      <div class="login-body">
        <n-form ref="loginFormRef" :model="form" :rules="loginRules" @keyup.enter="handleLogin">
          <n-form-item :label="t('login.username')" path="username">
            <n-input v-model:value="form.username" :placeholder="t('login.usernameRequired')" size="large" :input-props="{ autocomplete: 'username' }">
              <template #prefix>
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="#94a3b8" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
              </template>
            </n-input>
          </n-form-item>
          <n-form-item :label="t('login.password')" path="password">
            <n-input v-model:value="form.password" type="password" show-password-on="click" :placeholder="t('login.passwordRequired')" size="large" :input-props="{ autocomplete: 'current-password' }">
              <template #prefix>
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="#94a3b8" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
              </template>
            </n-input>
          </n-form-item>
          <n-button type="primary" block size="large" @click="handleLogin" :loading="loading" style="margin-top:8px;font-weight:600">{{ t('login.loginButton') }}</n-button>
        </n-form>
        <!-- UX-03: 生产环境不再只留一个空白信息图标——折叠帮助文字给出忘记密码的
             明确恢复路径（首次启动随机密码位置 / 环境变量重置流程） -->
        <div class="login-hint">
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="#94a3b8" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4 M12 8h.01"/></svg>
          <details class="login-hint-details">
            <summary>{{ t('login.forgotPasswordTitle') }}</summary>
            <span>{{ t('login.forgotPasswordHelp') }}</span>
          </details>
        </div>
        <!-- FIXED: 登录页底部显示版本号（用户建议，NAS Docker 用户排查需提供版本） -->
        <div class="login-version">ProtoForge v{{ appVersion || '…' }}</div>
        <!-- 服务与支持入口：登录受困用户（密码/环境问题）的出口，页面为公开路由。
             UX-03: 改用 router-link 避免原生 <a> 触发整页刷新 -->
        <router-link class="login-support" to="/services">{{ t('login.supportLink') }} →</router-link>
      </div>
      <!-- UX-03: 登录页补齐中英文切换 -->
      <n-button quaternary size="small" round class="login-lang" @click="toggleLocale" aria-label="Switch language">
        {{ locale === 'zh' ? 'EN' : '中文' }}
      </n-button>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { NForm, NFormItem, NInput, NButton, useMessage } from 'naive-ui'
import api from '../api.js'
import { useI18n } from '../i18n.js'
import { fetchAppVersion } from '../version.js'

const { t, locale, setLocale } = useI18n()
function toggleLocale() {
  setLocale(locale.value === 'zh' ? 'en' : 'zh')
}
const message = useMessage()
const loading = ref(false)
const form = ref({ username: '', password: '' })
const isDev = ref(import.meta.env.DEV)
const loginFormRef = ref(null)
// FIXED: 登录页展示版本号（/health 公开端点，登录前可取）
const appVersion = ref('')
onMounted(() => { fetchAppVersion().then(v => { appVersion.value = v }).catch(() => {}) })
const loginRules = computed(() => ({
  username: [{ required: true, message: t('login.usernameRequired'), trigger: 'blur' }],
  password: [{ required: true, message: t('login.passwordRequired'), trigger: 'blur' }],
}))
const emit = defineEmits(['login-success'])

async function handleLogin() {
  if (loading.value) return
  try { await loginFormRef.value?.validate() } catch { return }
  loading.value = true
  try {
    const res = await api.login(form.value.username, form.value.password)
    if (!res?.access_token) {
      message.error(t('login.loginFailed'))
      localStorage.removeItem('token')
      localStorage.removeItem('refresh_token')
      localStorage.removeItem('username')
      localStorage.removeItem('role')
      return
    }
    localStorage.setItem('token', res.access_token)
    if (res.refresh_token) {
      localStorage.setItem('refresh_token', res.refresh_token)
    }
    if (res.username) localStorage.setItem('username', res.username)
    if (res.role) localStorage.setItem('role', res.role)
    // FIXED(IKQA71): 登录时检测本机与服务器时钟偏差（iat = 签发时的服务器时间）。
    // 本机时钟偏差过大会导致 token 在浏览器侧被误判过期、登录后即被踢回登录页。
    try {
      const parts = res.access_token.split('.')
      if (parts.length === 3) {
        const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/')
        const payload = JSON.parse(decodeURIComponent(atob(base64).split('').map(c =>
          '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2)
        ).join('')))
        const skewMin = Math.round((Date.now() / 1000 - (payload.iat || 0)) / 6) / 10
        if (Math.abs(skewMin) > 2) {
          message.warning(t('login.clockSkewWarning', { minutes: skewMin }), { duration: 8000 })
        }
      }
    } catch { /* 时钟检测失败不影响登录 */ }
    message.success(t('login.loginSuccess'))
    emit('login-success', res)
  } catch (e) {
    message.error(t('login.loginFailed') + ': ' + (e.response?.data?.detail || e.message || 'Unknown error'))  // FIXED: error message was undefined on network/CORS errors
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-container {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}
.login-card {
  width: min(420px, 90vw);
  background: white;
  border-radius: 20px;
  overflow: hidden;
  box-shadow: 0 25px 50px -12px rgba(0,0,0,0.25);
}
.login-header {
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  padding: 32px 32px 24px;
  text-align: center;
}
.login-body {
  padding: 32px;
}
.login-hint {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  margin-top: 16px;
  font-size: 12px;
  color: #94a3b8;
}
/* FIXED: 登录页底部版本号 */
.login-version {
  text-align: center;
  margin-top: 14px;
  font-size: 12px;
  color: #94a3b8;
  user-select: text;
}
/* 服务与支持入口（登录受困用户的出口） */
.login-support {
  display: block;
  text-align: center;
  margin-top: 10px;
  font-size: 12px;
  color: #94a3b8;
  text-decoration: none;
}
.login-support:hover {
  color: #6366f1;
}
/* UX-03: 忘记密码折叠帮助 */
.login-hint-details {
  text-align: left;
  max-width: 340px;
  user-select: text;
}
.login-hint-details summary {
  cursor: pointer;
  color: #64748b;
  outline: none;
}
.login-hint-details span {
  display: block;
  margin-top: 6px;
  color: #94a3b8;
  line-height: 1.6;
  user-select: text;
}
/* UX-03: 登录页语言切换按钮 */
.login-lang {
  position: absolute;
  top: 16px;
  right: 16px;
  color: rgba(255, 255, 255, 0.9);
}
</style>
