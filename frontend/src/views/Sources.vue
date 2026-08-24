<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { getSources, addSource, removeSource } from '../api/index.js'

const router = useRouter()
const sources = ref([])
const loading = ref(true)
const submitting = ref(false)
const error = ref('')

// 添加表单
const showForm = ref(false)
const form = ref({
  name: '',
  type: 'rss',
  url: '',
  schedule: '*/5 * * * *',
  category: '',
  enabled: true,
})

onMounted(async () => {
  await loadSources()
})

async function loadSources() {
  loading.value = true
  try {
    const res = await getSources()
    sources.value = res.data.sources || []
  } catch (e) {
    console.error(e)
    error.value = '加载数据源失败'
  } finally {
    loading.value = false
  }
}

async function handleAdd() {
  const name = form.value.name.trim()
  if (!name) {
    error.value = '数据源名称不能为空'
    return
  }
  if (!form.value.url.trim()) {
    error.value = '数据源 URL 不能为空'
    return
  }
  submitting.value = true
  error.value = ''
  try {
    const res = await addSource({ ...form.value, name })
    sources.value = res.data.sources || []
    form.value = { name: '', type: 'rss', url: '', schedule: '*/5 * * * *', category: '', enabled: true }
    showForm.value = false
  } catch (e) {
    error.value = '添加失败: ' + (e.response?.data?.detail || e.message)
  } finally {
    submitting.value = false
  }
}

async function handleRemove(name) {
  if (!confirm(`确定要删除数据源「${name}」吗？此操作不可恢复。`)) return
  error.value = ''
  try {
    const res = await removeSource(name)
    sources.value = res.data.sources || []
  } catch (e) {
    error.value = '移除失败: ' + (e.response?.data?.detail || e.message)
  }
}

function openSettings(name) {
  router.push(`/sources/${encodeURIComponent(name)}/settings`)
}

// 仅 B 站 API 源显示「设置」按钮（只有它们有播放量/点赞等热度数据可筛选）
function isBiliSource(s) {
  return s.type === 'api' && /bilibili/i.test(s.url || '')
}

function typeIcon(type) {
  return { rss: '📡', web: '🌐', dynamic: '🎭', api: '🔌' }[type] || '📄'
}

const typeOptions = [
  { value: 'rss', label: 'RSS/Atom' },
  { value: 'web', label: '静态网页' },
  { value: 'dynamic', label: '动态网页' },
  { value: 'api', label: 'API 接口' },
]

function toggleForm() {
  showForm.value = !showForm.value
  if (!showForm.value) {
    error.value = ''
  }
}
</script>

<template>
  <div class="sources-page">
    <header class="page-header">
      <div class="header-left">
        <h1>数据源管理</h1>
        <span class="count">{{ sources.length }} 个</span>
      </div>
      <button class="add-source-btn" @click="toggleForm">
        {{ showForm ? '取消' : '+ 添加数据源' }}
      </button>
    </header>

    <!-- 添加表单 -->
    <div v-if="showForm" class="add-form-section">
      <form class="source-form" @submit.prevent="handleAdd">
        <div class="form-row">
          <div class="form-group flex-1">
            <label>名称 *</label>
            <input v-model="form.name" type="text" placeholder="如: 36kr_ai" :disabled="submitting" />
          </div>
          <div class="form-group">
            <label>类型</label>
            <select v-model="form.type" :disabled="submitting">
              <option v-for="opt in typeOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
          </div>
        </div>
        <div class="form-row">
          <div class="form-group flex-1">
            <label>URL *</label>
            <input v-model="form.url" type="url" placeholder="https://example.com/feed" :disabled="submitting" />
          </div>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label>Cron 调度</label>
            <input v-model="form.schedule" type="text" placeholder="*/5 * * * *" :disabled="submitting" />
          </div>
          <div class="form-group">
            <label>分类</label>
            <input v-model="form.category" type="text" placeholder="如: 行业动态" :disabled="submitting" />
          </div>
          <div class="form-group checkbox-group">
            <label class="checkbox-label">
              <input v-model="form.enabled" type="checkbox" :disabled="submitting" />
              <span>启用</span>
            </label>
          </div>
        </div>
        <p v-if="error" class="error-msg">{{ error }}</p>
        <div class="form-actions">
          <button type="submit" class="submit-btn" :disabled="submitting">
            {{ submitting ? '添加中...' : '添加' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 数据源列表 -->
    <div v-if="loading" class="loading">加载中...</div>

    <div v-else-if="sources.length === 0" class="empty-state">
      <div class="empty-icon">📡</div>
      <p>暂无数据源，点击右上角添加</p>
    </div>

    <div v-else class="source-list">
      <div v-for="s in sources" :key="s.name" class="source-card" :class="s.enabled !== false ? 'enabled' : 'disabled'">
        <div class="card-header">
          <span class="type-icon">{{ typeIcon(s.type) }}</span>
          <span class="source-name">{{ s.name }}</span>
          <span class="status-badge" :class="s.enabled !== false ? 'on' : 'off'">
            {{ s.enabled !== false ? '启用' : '禁用' }}
          </span>
          <button v-if="isBiliSource(s)" class="settings-btn" @click="openSettings(s.name)" title="筛选设置">
            设置
          </button>
          <button class="remove-btn" @click="handleRemove(s.name)" title="移除数据源">
            <svg viewBox="0 0 20 20" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M5 5l10 10M15 5l-10 10"/>
            </svg>
          </button>
        </div>
        <div class="card-body">
          <div class="info-row"><span class="label">类型</span><span class="value">{{ s.type }}</span></div>
          <div class="info-row"><span class="label">分类</span><span class="value">{{ s.category || '-' }}</span></div>
          <div class="info-row"><span class="label">频率</span><span class="value">{{ s.schedule || '-' }}</span></div>
          <div class="info-row" v-if="s.weight"><span class="label">权重</span><span class="value">{{ s.weight }}</span></div>
          <div class="url-row">
            <a :href="s.url" target="_blank" class="url">{{ s.url }}</a>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sources-page { max-width: 960px; margin: 0 auto; padding: 24px; }

.page-header {
  display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px;
}
.header-left { display: flex; align-items: baseline; gap: 12px; }
.page-header h1 { margin: 0; font-size: 1.5rem; }
.count { color: #888; font-size: .9rem; }

.add-source-btn {
  padding: 8px 18px; background: var(--primary); color: white;
  border: none; border-radius: 8px; font-size: .9rem; font-weight: 500;
  cursor: pointer; transition: opacity .15s;
}
.add-source-btn:hover { opacity: .9; }

/* 添加表单 */
.add-form-section {
  background: #f8faff; border: 1px solid #dbeafe; border-radius: 12px;
  padding: 20px; margin-bottom: 24px;
}
.source-form { display: flex; flex-direction: column; gap: 14px; }
.form-row { display: flex; gap: 14px; flex-wrap: wrap; }
.form-group { display: flex; flex-direction: column; gap: 4px; min-width: 140px; }
.form-group.flex-1 { flex: 1; min-width: 200px; }
.form-group label { font-size: .8rem; color: #555; font-weight: 500; }
.form-group input, .form-group select {
  padding: 8px 12px; border: 1px solid #d0d5dd; border-radius: 8px;
  font-size: .9rem; outline: none; transition: border-color .2s;
}
.form-group input:focus, .form-group select:focus {
  border-color: var(--primary); box-shadow: 0 0 0 3px rgba(37,99,235,.1);
}
.form-group input:disabled { background: #f5f5f5; }
.form-group select { background: white; }
.checkbox-group { justify-content: flex-end; }
.checkbox-label {
  display: flex; align-items: center; gap: 6px;
  padding: 8px 0; cursor: pointer;
}
.checkbox-label input[type="checkbox"] { width: 16px; height: 16px; cursor: pointer; }
.form-actions { padding-top: 4px; }
.submit-btn {
  padding: 8px 28px; background: var(--primary); color: white;
  border: none; border-radius: 8px; font-size: .9rem; font-weight: 500;
  cursor: pointer; transition: opacity .15s;
}
.submit-btn:hover { opacity: .9; }
.submit-btn:disabled { opacity: .5; cursor: not-allowed; }

.error-msg { color: #dc2626; font-size: .85rem; margin: 0; }

.loading { text-align: center; color: #888; padding: 48px; }

.empty-state {
  text-align: center; padding: 48px 24px; color: #999;
  border: 2px dashed #e0e0e0; border-radius: 16px;
}
.empty-icon { font-size: 2.5rem; margin-bottom: 12px; }
.empty-state p { font-size: .9rem; }

.source-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 16px; }
.source-card {
  border: 1px solid var(--border, #e0e0e0); border-radius: 12px;
  overflow: hidden; background: var(--card-bg, #fff);
  transition: box-shadow .15s;
  position: relative;
}
.source-card:hover { box-shadow: 0 2px 8px rgba(0,0,0,.08); }
.source-card.disabled { opacity: .6; }

.card-header {
  display: flex; align-items: center; gap: 10px;
  padding: 14px 16px; border-bottom: 1px solid #f0f0f0;
}
.type-icon { font-size: 1.2rem; }
.source-name { font-weight: 600; font-size: .95rem; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.status-badge {
  font-size: .75rem; padding: 2px 10px; border-radius: 12px;
}
.status-badge.on { background: #e8f5e9; color: #2e7d32; }
.status-badge.off { background: #f5f5f5; color: #999; }

.remove-btn {
  display: flex; align-items: center; justify-content: center;
  width: 28px; height: 28px; border: none; border-radius: 50%;
  background: transparent; color: #ccc; cursor: pointer;
  transition: all .15s; flex-shrink: 0;
}
.remove-btn:hover { background: #fee2e2; color: #dc2626; }

.settings-btn {
  padding: 4px 12px; border: none; border-radius: 6px;
  background: var(--primary, #2563eb); color: white;
  font-size: .78rem; font-weight: 500; cursor: pointer;
  transition: opacity .15s; flex-shrink: 0;
}
.settings-btn:hover { opacity: .85; }

.card-body { padding: 14px 16px; }
.info-row { display: flex; gap: 8px; font-size: .85rem; margin-bottom: 6px; }
.label { color: #888; min-width: 40px; }
.value { color: #333; }
.url-row { margin-top: 8px; }
.url {
  font-size: .8rem; color: #2563eb; word-break: break-all;
  text-decoration: none;
}
.url:hover { text-decoration: underline; }
</style>
