<script setup>
import { ref, onMounted } from 'vue'
import { getSources } from '../api/index.js'

const sources = ref([])
const loading = ref(true)

onMounted(async () => {
  try {
    const res = await getSources()
    sources.value = res.data.sources || []
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
})

function typeIcon(type) {
  return { rss: '📡', web: '🌐', dynamic: '🎭', api: '🔌' }[type] || '📄'
}
</script>

<template>
  <div class="sources-page">
    <header class="page-header">
      <h1>数据源</h1>
      <span class="count">{{ sources.length }} 个</span>
    </header>

    <div v-if="loading" class="loading">加载中...</div>

    <div v-else class="source-list">
      <div v-for="s in sources" :key="s.name" class="source-card" :class="s.enabled !== false ? 'enabled' : 'disabled'">
        <div class="card-header">
          <span class="type-icon">{{ typeIcon(s.type) }}</span>
          <span class="source-name">{{ s.name }}</span>
          <span class="status-badge" :class="s.enabled !== false ? 'on' : 'off'">
            {{ s.enabled !== false ? '启用' : '禁用' }}
          </span>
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
.page-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }
.page-header h1 { margin: 0; font-size: 1.5rem; }
.count { color: #888; font-size: .9rem; }
.loading { text-align: center; color: #888; padding: 48px; }

.source-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 16px; }
.source-card {
  border: 1px solid var(--border, #e0e0e0); border-radius: 12px;
  overflow: hidden; background: var(--card-bg, #fff);
  transition: box-shadow .15s;
}
.source-card:hover { box-shadow: 0 2px 8px rgba(0,0,0,.06); }
.source-card.disabled { opacity: .6; }

.card-header {
  display: flex; align-items: center; gap: 10px;
  padding: 14px 16px; border-bottom: 1px solid #f0f0f0;
}
.type-icon { font-size: 1.2rem; }
.source-name { font-weight: 600; font-size: .95rem; flex: 1; }
.status-badge {
  font-size: .75rem; padding: 2px 10px; border-radius: 12px;
}
.status-badge.on { background: #e8f5e9; color: #2e7d32; }
.status-badge.off { background: #f5f5f5; color: #999; }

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
