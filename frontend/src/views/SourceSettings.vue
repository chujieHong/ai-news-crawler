<script setup>
import { reactive, ref, onMounted, onBeforeUnmount, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getSources, updateSourceFilter } from '../api/index.js'

const route = useRoute()
const router = useRouter()
const sourceName = String(route.params.name || '')

const filters = reactive({
  play: { min: '', max: '' },
  like: { min: '', max: '' },
  coin: { min: '', max: '' },
  favorite: { min: '', max: '' },
})

const loading = ref(true)
const saving = ref(false)
const message = ref('')
const error = ref('')
const notFound = ref(false)

// toast 弹窗（3 秒自动消失）
const toast = ref('')
const toastType = ref('success') // success | error
let toastTimer = null
let backTimer = null
let isUnmounted = false

// 组件卸载时清理所有定时器，防止保存成功后的「自动返回」定时器残留，
// 在用户下次进入页面时突然触发 goBack 把页面弹走（孤儿定时器 bug）
onBeforeUnmount(() => {
  isUnmounted = true
  if (toastTimer) clearTimeout(toastTimer)
  if (backTimer) clearTimeout(backTimer)
})

function showToast(text, type = 'success') {
  toast.value = text
  toastType.value = type
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => {
    toast.value = ''
  }, 3000)
}

function goBack() {
  if (window.history.length > 1) {
    router.back()
  } else {
    router.push('/sources')
  }
}

const metricLabels = {
  play: '播放量',
  like: '点赞',
  coin: '投币',
  favorite: '收藏',
}

onMounted(async () => {
  try {
    const res = await getSources()
    const src = (res.data.sources || []).find((s) => s.name === sourceName)
    if (!src) {
      notFound.value = true
      error.value = `数据源「${sourceName}」不存在`
      return
    }
    const flt = src.api_params?.filter || {}
    for (const key of Object.keys(filters)) {
      const bounds = flt[key]
      if (!bounds || typeof bounds !== 'object') continue
      filters[key].min = bounds.min != null ? String(bounds.min) : ''
      filters[key].max = bounds.max != null ? String(bounds.max) : ''
    }
  } catch (e) {
    error.value = '加载失败: ' + (e.response?.data?.detail || e.message)
  } finally {
    loading.value = false
  }
})

function parseNum(v) {
  // 输入框留空/清空后 v-model 可能为 null 或 ''，统一转字符串处理
  const s = String(v ?? '').trim()
  if (s === '') return null
  const n = Number(s)
  return Number.isInteger(n) && n >= 0 ? n : null
}

function handleConfirm() {
  error.value = ''
  message.value = ''
  // 校验：任一指标 min > max 报错
  for (const [key, bounds] of Object.entries(filters)) {
    const minStr = String(bounds.min ?? '').trim()
    const maxStr = String(bounds.max ?? '').trim()
    const min = minStr === '' ? null : Number(minStr)
    const max = maxStr === '' ? null : Number(maxStr)
    if (min != null && (!Number.isInteger(min) || min < 0)) {
      error.value = `${metricLabels[key]}的下限需为非负整数`
      return
    }
    if (max != null && (!Number.isInteger(max) || max < 0)) {
      error.value = `${metricLabels[key]}的上限需为非负整数`
      return
    }
    if (min != null && max != null && min > max) {
      error.value = `${metricLabels[key]}的下限不能大于上限`
      return
    }
  }
  // 组装配置：空值 → null（不限制）
  const payload = {}
  for (const [key, bounds] of Object.entries(filters)) {
    payload[key] = {
      min: parseNum(bounds.min),
      max: parseNum(bounds.max),
    }
  }
  saving.value = true
  updateSourceFilter(sourceName, payload)
    .then(() => {
      // 保存请求可能在页面已卸载后才返回，不再弹 toast 也不自动返回
      if (isUnmounted) return
      // 保存成功：弹 3 秒后自动消失的「保存成功！」toast
      showToast('保存成功！', 'success')
      backTimer = setTimeout(() => {
        if (isUnmounted) return
        goBack()
      }, 3000)
    })
    .catch((e) => {
      // 保存失败：弹「保存失败」toast
      showToast('保存失败', 'error')
      console.error('保存筛选失败:', e.response?.data?.detail || e.message)
    })
    .finally(() => {
      saving.value = false
    })
}

function handleBack() {
  router.back()
}

const pageTitle = computed(() => {
  if (notFound.value) return '数据源设置'
  return `「${sourceName}」筛选设置`
})
</script>

<template>
  <!-- 全局 toast 弹窗：3 秒后自动消失 -->
  <transition name="toast-fade">
    <div v-if="toast" class="toast" :class="toastType">{{ toast }}</div>
  </transition>

  <div class="settings-page">
    <header class="page-header">
      <h1>{{ pageTitle }}</h1>
      <p class="subtitle">设置收录视频的热度筛选区间，抓取时自动过滤区间外的视频</p>
    </header>

    <div v-if="loading" class="loading">加载中...</div>

    <template v-else>
      <!-- 筛选 -->
      <section class="setting-section">
        <h2 class="section-title">筛选</h2>
        <div class="setting-content">
          <p class="section-desc">留空表示不限制。保存后，播放量/点赞/投币/收藏不在区间内的视频不会被收录。</p>

          <div v-for="(label, key) in metricLabels" :key="key" class="metric-row">
            <span class="metric-label">{{ label }}</span>
            <input v-model="filters[key].min" type="number" min="0" step="1"
                   class="bound-input" placeholder="下限" :disabled="saving" />
            <span class="tilde">~</span>
            <input v-model="filters[key].max" type="number" min="0" step="1"
                   class="bound-input" placeholder="上限" :disabled="saving" />
          </div>

          <p class="hint">提示：B 站搜索接口不返回投币数，投币筛选仅对「相关推荐」扩展的视频生效。</p>

          <p v-if="message" class="success-msg">{{ message }}</p>
          <p v-if="error" class="error-msg">{{ error }}</p>
        </div>
      </section>

      <!-- 操作按钮 -->
      <div class="action-bar">
        <button class="confirm-btn" :disabled="saving" @click="handleConfirm">
          {{ saving ? '保存中...' : '确认' }}
        </button>
        <button class="back-btn" @click="handleBack">返回</button>
      </div>
    </template>
  </div>
</template>

<style scoped>
/* toast 弹窗：固定在屏幕顶部居中，3 秒后自动消失 */
.toast {
  position: fixed;
  top: 24px;
  left: 50%;
  transform: translateX(-50%);
  padding: 12px 32px;
  border-radius: 10px;
  color: #fff;
  font-size: .95rem;
  font-weight: 500;
  box-shadow: 0 6px 20px rgba(0, 0, 0, .18);
  z-index: 9999;
  white-space: nowrap;
}
.toast.success { background: #16a34a; }
.toast.error { background: #dc2626; }
.toast-fade-enter-active, .toast-fade-leave-active {
  transition: opacity .25s, transform .25s;
}
.toast-fade-enter-from, .toast-fade-leave-to {
  opacity: 0;
  transform: translateX(-50%) translateY(-12px);
}

.settings-page { max-width: 720px; margin: 0 auto; padding: 24px; }

.page-header { margin-bottom: 28px; }
.page-header h1 { margin: 0 0 8px; font-size: 1.5rem; }
.subtitle { color: #888; font-size: .85rem; line-height: 1.5; }

.loading { text-align: center; color: #888; padding: 48px; }

.setting-section { margin-bottom: 16px; }
.section-title { font-size: 1rem; color: #333; margin-bottom: 12px; font-weight: 600; }

/* 缩进的内容区 */
.setting-content { margin-left: 28px; }
.section-desc { color: #888; font-size: .85rem; margin-bottom: 16px; line-height: 1.5; }

.metric-row {
  display: flex; align-items: center; gap: 10px; margin-bottom: 12px;
}
.metric-label { width: 52px; font-size: .9rem; color: #333; flex-shrink: 0; }
.bound-input {
  width: 120px; padding: 8px 12px;
  border: 2px solid var(--border, #e0e0e0); border-radius: 10px;
  font-size: .9rem; outline: none;
  transition: border-color .2s, box-shadow .2s;
}
.bound-input:focus {
  border-color: var(--primary, #2563eb); box-shadow: 0 0 0 3px rgba(37,99,235,.12);
}
.bound-input:disabled { background: #f5f5f5; }
.tilde { color: #999; font-size: .9rem; }

.hint { color: #b08a00; font-size: .8rem; margin-top: 16px; line-height: 1.5; }

.success-msg { color: #16a34a; font-size: .85rem; margin-top: 8px; }
.error-msg { color: #dc2626; font-size: .85rem; margin-top: 8px; }

/* 底部操作按钮：隔开一段距离，居中 */
.action-bar {
  display: flex; justify-content: center; gap: 14px;
  margin-top: 32px; padding-bottom: 8px;
}
.confirm-btn {
  padding: 10px 32px; background: #16a34a; color: white;
  border: none; border-radius: 10px; font-size: .95rem; font-weight: 500;
  cursor: pointer; transition: opacity .15s;
}
.confirm-btn:hover { opacity: .9; }
.confirm-btn:disabled { opacity: .5; cursor: not-allowed; }

.back-btn {
  padding: 10px 32px; background: #111827; color: white;
  border: none; border-radius: 10px; font-size: .95rem; font-weight: 500;
  cursor: pointer; transition: opacity .15s;
}
.back-btn:hover { opacity: .85; }
</style>
