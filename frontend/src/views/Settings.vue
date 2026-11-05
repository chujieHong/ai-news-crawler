<script setup>
import { ref, onMounted } from 'vue'
import { getCrawlInterval, setCrawlInterval, setToken } from '../api/index.js'
import Icon from '../components/Icon.vue'
import StatePanel from '../components/StatePanel.vue'
import { errorMessage } from '../utils/format.js'
const accessToken = ref(''),
  accessMessage = ref('')
async function saveAccess() {
  setToken(accessToken.value.trim())
  accessToken.value = ''
  accessMessage.value = '令牌设置已应用，仅保留在当前浏览器会话。'
  await load()
}
const minutes = ref(''),
  saving = ref(false),
  loading = ref(true),
  current = ref(null)
const message = ref(''),
  error = ref(''),
  loadError = ref('')
async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const data = (await getCrawlInterval()).data
    current.value = data.minutes || null
    minutes.value = data.minutes ? String(data.minutes) : ''
  } catch (e) {
    loadError.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}
onMounted(load)
async function save() {
  const value = Number(minutes.value)
  if (!Number.isInteger(value) || value < 1) {
    error.value = '请输入大于 0 的整数（分钟）。'
    message.value = ''
    return
  }
  saving.value = true
  error.value = ''
  message.value = ''
  try {
    const res = await setCrawlInterval(value)
    current.value = value
    message.value = res.data.message || '设置已保存。'
  } catch (e) {
    error.value = errorMessage(e, '保存失败，请重试。')
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <div class="page-shell narrow">
    <header class="page-header">
      <span class="eyebrow">AT YOUR OWN PACE</span>
      <h1>让发现，自有节奏。</h1>
      <p class="page-description">简单设置，持续关注。为信息流选择适合你的更新频率。</p>
    </header>
    <section class="panel token-panel">
      <div class="panel-heading"><h2>访问令牌</h2></div>
      <p class="muted caption">
        连接需要鉴权的服务时，输入管理员提供的 API 令牌。留空应用可清除本机已保存的令牌。
      </p>
      <form class="topic-add-form" @submit.prevent="saveAccess">
        <input
          v-model="accessToken"
          class="input"
          type="password"
          aria-label="API 访问令牌"
          placeholder="输入 API 令牌"
          autocomplete="off"
        /><button class="button primary">应用</button>
      </form>
      <p v-if="accessMessage" class="notice success" role="status">{{ accessMessage }}</p>
    </section>
    <StatePanel v-if="loading || loadError" :loading="loading" :error="loadError" @retry="load" />
    <section v-else class="panel">
      <div class="settings-summary">
        <span class="source-glyph"><Icon name="clock" :size="24" /></span>
        <div>
          <h2 style="font-size: 20px; font-weight: 600">自动抓取间隔</h2>
          <p>{{ current ? `当前每 ${current} 分钟更新一次` : '当前沿用各数据源的默认调度' }}</p>
        </div>
      </div>
      <hr class="settings-divider" />
      <p class="muted caption">设置统一的更新间隔，所有数据源将按此频率运行。</p>
      <form @submit.prevent="save">
        <div class="interval-row">
          <label class="field"
            ><span class="field-label">更新间隔</span
            ><input
              v-model="minutes"
              class="input"
              type="number"
              min="1"
              step="1"
              required
              aria-label="抓取间隔（分钟）"
              placeholder="例如：10"
              :disabled="saving" /></label
          ><span style="align-self: flex-end; padding-bottom: 13px">分钟</span
          ><button class="button primary" style="align-self: flex-end" :disabled="saving">
            {{ saving ? '保存中…' : '保存设置' }}
          </button>
        </div>
      </form>
      <p v-if="message" role="status" class="notice success">
        <Icon name="check" :size="16" />{{ message }}
      </p>
      <p v-if="error" role="alert" class="notice error">{{ error }}</p>
      <p class="help-note">新设置保存后即时生效。适当增加间隔，可减少频繁请求。</p>
    </section>
  </div>
</template>
