<script setup>
import { reactive, ref, computed, watch, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getSources, updateSourceFilter } from '../api/index.js'
import Icon from '../components/Icon.vue'
import StatePanel from '../components/StatePanel.vue'
import { errorMessage } from '../utils/format.js'
const route = useRoute(),
  router = useRouter()
const sourceName = computed(() => String(route.params.name || ''))
const filters = reactive({
  play: { min: '', max: '' },
  like: { min: '', max: '' },
  coin: { min: '', max: '' },
  favorite: { min: '', max: '' },
})
const metricLabels = { play: '播放量', like: '点赞', coin: '投币', favorite: '收藏' }
const loading = ref(true),
  saving = ref(false),
  error = ref(''),
  loadError = ref(''),
  notFound = ref(false)
const toast = ref(''),
  toastType = ref('success')
let backTimer,
  toastTimer,
  requestId = 0,
  unmounted = false
function clearTimers() {
  clearTimeout(backTimer)
  clearTimeout(toastTimer)
}
onBeforeUnmount(() => {
  unmounted = true
  clearTimers()
})
async function load() {
  const id = ++requestId
  clearTimers()
  toast.value = ''
  loading.value = true
  loadError.value = ''
  notFound.value = false
  error.value = ''
  try {
    const res = await getSources()
    if (id !== requestId || unmounted) return
    const source = (res.data.sources || []).find((item) => item.name === sourceName.value)
    if (!source) {
      notFound.value = true
      return
    }
    for (const [key, bounds] of Object.entries(filters)) {
      bounds.min = source.api_params?.filter?.[key]?.min ?? ''
      bounds.max = source.api_params?.filter?.[key]?.max ?? ''
    }
  } catch (e) {
    if (id === requestId) loadError.value = errorMessage(e)
  } finally {
    if (id === requestId) loading.value = false
  }
}
watch(sourceName, load, { immediate: true })
function goBack() {
  router.push('/sources')
}
async function handleConfirm() {
  error.value = ''
  const payload = {}
  for (const [key, bounds] of Object.entries(filters)) {
    const min = String(bounds.min ?? '').trim() === '' ? null : Number(bounds.min)
    const max = String(bounds.max ?? '').trim() === '' ? null : Number(bounds.max)
    if ([min, max].some((value) => value !== null && (!Number.isInteger(value) || value < 0))) {
      error.value = `${metricLabels[key]}的上下限需为非负整数。`
      return
    }
    if (min !== null && max !== null && min > max) {
      error.value = `${metricLabels[key]}的下限不能大于上限。`
      return
    }
    payload[key] = { min, max }
  }
  saving.value = true
  const name = sourceName.value
  try {
    await updateSourceFilter(name, payload)
    if (unmounted || sourceName.value !== name) return
    clearTimers()
    toast.value = '筛选已保存'
    toastType.value = 'success'
    toastTimer = setTimeout(() => {
      toast.value = ''
    }, 3000)
    backTimer = setTimeout(goBack, 3000)
  } catch (e) {
    if (!unmounted && sourceName.value === name) error.value = errorMessage(e, '保存失败，请重试。')
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <transition name="toast-fade"
    ><div v-if="toast" class="toast" :class="toastType" role="status">{{ toast }}</div></transition
  >
  <div class="page-shell narrow">
    <router-link to="/sources" class="text-link back-link"
      ><Icon name="back" :size="16" /> 返回数据源</router-link
    >
    <header class="page-header">
      <span class="eyebrow">A MORE THOUGHTFUL FILTER</span>
      <h1>让收录，更合心意。</h1>
      <p class="page-description">
        {{ sourceName }} · 自定义视频热度区间，让每一次收录更贴近你的期待。
      </p>
    </header>
    <StatePanel
      v-if="loading || loadError || notFound"
      :loading="loading"
      :error="loadError || (notFound ? '此数据源不存在，请返回数据源列表。' : '')"
      @retry="load"
    />
    <form v-else class="panel" @submit.prevent="handleConfirm">
      <div class="panel-heading">
        <h2>热度筛选</h2>
        <span class="badge blue">Bilibili</span>
      </div>
      <p class="muted caption">留空表示不限制。区间外的视频将不被收录。</p>
      <div class="metric-table">
        <div class="metric-table-header">
          <span>指标</span><span>最低</span><span></span><span>最高</span>
        </div>
        <div v-for="(label, key) in metricLabels" :key="key" class="metric-row">
          <label class="metric-label" :for="`${key}-min`">{{ label }}</label
          ><input
            :id="`${key}-min`"
            v-model="filters[key].min"
            type="number"
            min="0"
            step="1"
            class="input"
            placeholder="不限"
            :aria-label="`${label}最低值`"
            :disabled="saving"
          /><span>—</span
          ><input
            v-model="filters[key].max"
            type="number"
            min="0"
            step="1"
            class="input"
            placeholder="不限"
            :aria-label="`${label}最高值`"
            :disabled="saving"
          />
        </div>
      </div>
      <p class="help-note">B 站搜索接口不返回投币数，投币筛选仅对「相关推荐」扩展的视频生效。</p>
      <p v-if="error" class="notice error" role="alert">{{ error }}</p>
      <div class="form-actions">
        <button type="button" class="button secondary" :disabled="saving" @click="goBack">
          返回</button
        ><button type="submit" class="button primary" :disabled="saving">
          {{ saving ? '保存中…' : '保存筛选' }}
        </button>
      </div>
    </form>
  </div>
</template>
