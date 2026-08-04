<script setup>
import { ref, onMounted } from 'vue'
import { getCrawlInterval, setCrawlInterval } from '../api/index.js'

const minutes = ref('')
const saving = ref(false)
const message = ref('')
const error = ref('')

onMounted(async () => {
  try {
    const res = await getCrawlInterval()
    if (res.data.minutes) {
      minutes.value = String(res.data.minutes)
    }
  } catch (_) {
    // 接口不可用时静默，保持空输入框
  }
})

async function handleSave() {
  const val = parseInt(minutes.value, 10)
  if (!Number.isInteger(val) || val < 1) {
    error.value = '请输入大于 0 的整数（分钟）'
    return
  }
  saving.value = true
  error.value = ''
  message.value = ''
  try {
    const res = await setCrawlInterval(val)
    message.value = res.data.message || '已保存'
  } catch (e) {
    error.value = '保存失败: ' + (e.response?.data?.detail || e.message)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="settings-page">
    <header class="page-header">
      <h1>设置</h1>
      <p class="subtitle">系统设置</p>
    </header>

    <!-- 爬取间隔 -->
    <section class="setting-section">
      <h2 class="section-title">爬取间隔</h2>
      <div class="setting-content">
        <p class="section-desc">设置自动抓取的间隔时间（单位：分钟）。设置后所有数据源统一按该间隔运行；留空表示沿用各源默认频率。</p>
        <div class="interval-form">
          <input
            v-model="minutes"
            type="number"
            min="1"
            step="1"
            class="interval-input"
            placeholder="如：10"
          />
          <span class="unit">分钟</span>
          <button
            class="save-btn"
            :disabled="saving"
            @click="handleSave"
          >
            {{ saving ? '保存中...' : '确定' }}
          </button>
        </div>
        <p v-if="message" class="success-msg">{{ message }}</p>
        <p v-if="error" class="error-msg">{{ error }}</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.settings-page { max-width: 720px; margin: 0 auto; padding: 24px; }

.page-header { margin-bottom: 28px; }
.page-header h1 { margin: 0 0 8px; font-size: 1.5rem; }
.subtitle { color: #888; font-size: .85rem; line-height: 1.5; }

.setting-section { margin-bottom: 32px; }
.section-title { font-size: 1rem; color: #333; margin-bottom: 12px; font-weight: 600; }

/* 缩进的内容区 */
.setting-content { margin-left: 28px; }
.section-desc { color: #888; font-size: .85rem; margin-bottom: 12px; line-height: 1.5; }

.interval-form { display: flex; align-items: center; gap: 10px; }
.interval-input {
  width: 180px; padding: 10px 14px;
  border: 2px solid var(--border, #e0e0e0); border-radius: 10px;
  font-size: .95rem; outline: none;
  transition: border-color .2s, box-shadow .2s;
}
.interval-input:focus { border-color: var(--primary); box-shadow: 0 0 0 3px rgba(37,99,235,.12); }
.unit { color: #999; font-size: .9rem; white-space: nowrap; }

.save-btn {
  padding: 10px 24px; background: var(--primary); color: white;
  border: none; border-radius: 10px; font-size: .95rem; font-weight: 500;
  cursor: pointer; white-space: nowrap; transition: opacity .15s;
}
.save-btn:hover { opacity: .9; }
.save-btn:disabled { opacity: .5; cursor: not-allowed; }

.success-msg { color: #16a34a; font-size: .85rem; margin-top: 8px; }
.error-msg { color: #dc2626; font-size: .85rem; margin-top: 8px; }
</style>
