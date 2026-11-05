<script setup>
import { ref, onMounted } from 'vue'
import { getSources, addSource, removeSource } from '../api/index.js'
import Icon from '../components/Icon.vue'
import StatePanel from '../components/StatePanel.vue'
import { errorMessage, hostname } from '../utils/format.js'
const sources = ref([]),
  loading = ref(true),
  submitting = ref(false),
  removing = ref('')
const loadError = ref(''),
  error = ref(''),
  showForm = ref(false)
const emptyForm = () => ({
  name: '',
  type: 'rss',
  url: '',
  schedule: '*/5 * * * *',
  category: '',
  enabled: true,
})
const form = ref(emptyForm())
const typeOptions = [
  { value: 'rss', label: 'RSS / Atom' },
  { value: 'web', label: '静态网页' },
  { value: 'dynamic', label: '动态网页' },
  { value: 'api', label: 'API 接口' },
]
const typeName = (type) => typeOptions.find((item) => item.value === type)?.label || type
function toggleForm() {
  showForm.value = !showForm.value
  error.value = ''
}
async function load() {
  loading.value = true
  loadError.value = ''
  try {
    sources.value = (await getSources()).data.sources || []
  } catch (e) {
    loadError.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}
onMounted(load)
async function handleAdd() {
  if (!form.value.name.trim() || !form.value.url.trim()) {
    error.value = '请填写名称和 URL。'
    return
  }
  submitting.value = true
  error.value = ''
  try {
    sources.value =
      (await addSource({ ...form.value, name: form.value.name.trim(), url: form.value.url.trim() }))
        .data.sources || []
    form.value = emptyForm()
    showForm.value = false
  } catch (e) {
    error.value = errorMessage(e, '添加失败，请检查配置后重试。')
  } finally {
    submitting.value = false
  }
}
async function handleRemove(name) {
  if (!window.confirm(`确定删除数据源「${name}」？此操作不可恢复，已收录的资讯会保留。`)) return
  removing.value = name
  error.value = ''
  try {
    sources.value = (await removeSource(name)).data.sources || []
  } catch (e) {
    error.value = errorMessage(e, '移除失败，请重试。')
  } finally {
    removing.value = ''
  }
}
function isBili(source) {
  return source.type === 'api' && /bilibili/i.test(source.url || '')
}
</script>
<template>
  <div class="page-shell">
    <header class="page-header has-action">
      <div>
        <span class="eyebrow">CONNECTED SOURCES</span>
        <h1>发现，不止一处。</h1>
        <p class="page-description">连接值得关注的来源，汇成属于你的信息流。</p>
      </div>
      <button
        class="button"
        :class="showForm ? 'secondary' : 'primary'"
        :disabled="submitting"
        :aria-expanded="showForm"
        aria-controls="source-form"
        @click="toggleForm"
      >
        <Icon :name="showForm ? 'close' : 'plus'" :size="17" />{{
          showForm ? '取消添加' : '添加数据源'
        }}
      </button>
    </header>
    <section
      v-if="showForm"
      id="source-form"
      class="panel source-form-panel"
      aria-label="添加数据源"
    >
      <div class="panel-heading"><h2>一个新的信息入口。</h2></div>
      <form @submit.prevent="handleAdd">
        <div class="form-grid">
          <label class="field"
            ><span>名称</span
            ><input
              v-model="form.name"
              class="input"
              placeholder="例如：36kr_ai"
              required
              :disabled="submitting" /></label
          ><label class="field"
            ><span>来源类型</span
            ><select v-model="form.type" class="input" :disabled="submitting">
              <option v-for="option in typeOptions" :key="option.value" :value="option.value">
                {{ option.label }}
              </option>
            </select></label
          ><label class="field full"
            ><span>来源 URL</span
            ><input
              v-model="form.url"
              class="input"
              type="url"
              placeholder="https://example.com/feed"
              required
              :disabled="submitting" /></label
          ><label class="field"
            ><span>Cron 调度表达式</span
            ><input
              v-model="form.schedule"
              class="input"
              placeholder="*/5 * * * *"
              :disabled="submitting" /></label
          ><label class="field"
            ><span>分类（选填）</span
            ><input
              v-model="form.category"
              class="input"
              placeholder="例如：行业动态"
              :disabled="submitting"
          /></label>
        </div>
        <div class="form-actions">
          <label class="check-label" style="margin-right: auto"
            ><input
              v-model="form.enabled"
              type="checkbox"
              :disabled="submitting"
            />启用此来源</label
          ><button class="button primary" :disabled="submitting">
            {{ submitting ? '添加中…' : '添加数据源' }}
          </button>
        </div>
      </form>
    </section>
    <p v-if="error" class="notice error" role="alert">
      <Icon name="alert" :size="16" />{{ error }}
    </p>
    <StatePanel
      v-if="loading || loadError || !sources.length"
      :loading="loading"
      :error="loadError"
      title="从第一个来源开始。"
      description="添加一个 RSS、网页或 API 来源，开始你的信息之旅。"
      @retry="load"
    />
    <template v-else
      ><div class="panel-heading">
        <h2>所有数据源</h2>
        <span class="muted caption">{{ sources.length }} 个来源</span>
      </div>
      <div class="source-grid">
        <article v-for="source in sources" :key="source.name" class="source-card">
          <header class="source-card-header">
            <span class="source-glyph"><Icon :name="source.type" :size="23" /></span>
            <h2>{{ source.name }}</h2>
            <span class="badge" :class="{ success: source.enabled !== false }"
              ><i class="status-dot"></i>{{ source.enabled !== false ? '已启用' : '已停用' }}</span
            >
          </header>
          <a
            class="source-url"
            :href="source.url"
            target="_blank"
            rel="noopener noreferrer"
            :title="source.url"
            >{{ source.url }}</a
          >
          <dl class="source-details">
            <div>
              <dt>来源类型</dt>
              <dd>{{ typeName(source.type) }}</dd>
            </div>
            <div>
              <dt>分类</dt>
              <dd>{{ source.category || '未分类' }}</dd>
            </div>
            <div>
              <dt>默认调度</dt>
              <dd>{{ source.schedule || '未设置' }}</dd>
            </div>
            <div v-if="source.weight">
              <dt>权重</dt>
              <dd>{{ source.weight }}</dd>
            </div>
          </dl>
          <footer class="source-card-footer">
            <router-link
              v-if="isBili(source)"
              :to="`/sources/${encodeURIComponent(source.name)}/settings`"
              class="text-link"
              >热度筛选设置 <Icon name="chevron" :size="12" /></router-link
            ><span v-else class="muted caption">{{ hostname(source.url) }}</span
            ><button
              class="icon-button"
              :aria-label="`移除数据源 ${source.name}`"
              :disabled="Boolean(removing)"
              @click="handleRemove(source.name)"
            >
              <Icon name="trash" :size="16" />
            </button>
          </footer>
        </article></div
    ></template>
  </div>
</template>
