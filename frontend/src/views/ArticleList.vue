<script setup>
import { ref, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { getArticles, searchArticles, getSources } from '../api/index.js'

const router = useRouter()
const route = useRoute()

const articles = ref([])
const total = ref(0)
const page = ref(parseInt(route.query.page) || 1)
const pageSize = 20
const loading = ref(false)
const query = ref(route.query.q || '')
const sourceFilter = ref(route.query.source || '')
const sources = ref([])

onMounted(async () => {
  try {
    const res = await getSources()
    sources.value = res.data.sources || []
  } catch (_) {}
  if (route.query.q) {
    await doSearch()
  } else {
    await loadArticles()
  }
})

watch(page, () => {
  if (query.value) doSearch()
  else loadArticles()
})

async function loadArticles() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize }
    if (sourceFilter.value) params.source = sourceFilter.value
    const res = await getArticles(params)
    articles.value = res.data.items || []
    total.value = res.data.total || 0
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

async function doSearch() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize }
    if (sourceFilter.value) params.source = sourceFilter.value
    const res = query.value.trim()
      ? await searchArticles(query.value, params)
      : await getArticles(params)
    articles.value = res.data.items || []
    total.value = res.data.total || 0
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  page.value = 1
  const q = query.value.trim()
  router.replace({ query: { ...(q ? { q } : {}), page: '1' } })
  doSearch()
}

const totalPages = () => Math.ceil(total.value / pageSize)
</script>

<template>
  <div class="search-results-page">
    <!-- 顶部搜索栏（和首页风格一致） -->
    <div class="top-bar">
      <router-link to="/" class="logo-sm">Crawler Search</router-link>
      <form class="top-search" @submit.prevent="handleSearch">
        <input
          v-model="query"
          type="text"
          class="top-search-input"
          :placeholder="route.query.q || '搜索文章...'"
        />
        <select v-model="sourceFilter" class="top-filter">
          <option value="">全部来源</option>
          <option v-for="s in sources" :key="s.name" :value="s.name">{{ s.name }}</option>
        </select>
        <button type="submit" class="top-search-btn">搜索</button>
      </form>
    </div>

    <div v-if="loading" class="loading">搜索中...</div>

    <template v-else>
      <!-- 搜索结果统计 -->
      <div class="result-info" v-if="route.query.q">
        找到约 <strong>{{ total }}</strong> 条结果
        <span v-if="route.query.q"> — 搜索 "{{ route.query.q }}"</span>
      </div>
      <div class="result-info" v-else>
        共 <strong>{{ total }}</strong> 篇文章
      </div>

      <div v-if="articles.length === 0" class="empty">
        <p v-if="route.query.q">没有找到 "{{ route.query.q }}" 的相关结果</p>
        <p v-else>暂无文章，请先运行抓取</p>
      </div>

      <div class="results-list">
        <div
          v-for="a in articles"
          :key="a.id"
          class="result-card"
          @click="router.push(`/articles/${a.id}`)"
        >
          <div class="result-url">{{ a.url?.slice(0, 80) }}</div>
          <div class="result-title">{{ a.title || '(无标题)' }}</div>
          <div class="result-snippet" v-if="a.summary">{{ a.summary.slice(0, 250) }}</div>
          <div class="result-meta">
            <span class="source-tag">{{ a.source }}</span>
            <span v-if="a.category">{{ a.category }}</span>
            <span v-if="a.published">{{ new Date(a.published).toLocaleDateString('zh-CN') }}</span>
            <span v-if="a.relevance_score">相关度 {{ (a.relevance_score * 100).toFixed(0) }}%</span>
          </div>
        </div>
      </div>

      <!-- 分页 -->
      <div class="pagination" v-if="totalPages() > 1">
        <button :disabled="page <= 1" @click="page--" class="page-btn">← 上一页</button>
        <span class="page-info">{{ page }} / {{ totalPages() }}</span>
        <button :disabled="page >= totalPages()" @click="page++" class="page-btn">下一页 →</button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.search-results-page { max-width: 720px; margin: 0 auto; padding: 16px 24px 40px; }

/* 顶部搜索栏 */
.top-bar {
  display: flex; align-items: center; gap: 16px;
  padding-bottom: 16px; border-bottom: 1px solid #eee; margin-bottom: 16px;
}
.logo-sm { font-weight: 700; font-size: 1rem; color: var(--primary); text-decoration: none; white-space: nowrap; }
.top-search { display: flex; flex: 1; gap: 6px; }
.top-search-input {
  flex: 1; padding: 8px 14px; border: 2px solid #e0e0e0; border-radius: 24px;
  font-size: .9rem; outline: none; transition: border-color .2s;
}
.top-search-input:focus { border-color: var(--primary); }
.top-filter {
  padding: 6px 10px; border: 1px solid #ddd; border-radius: 8px;
  background: white; font-size: .85rem;
}
.top-search-btn {
  background: var(--primary); color: white; border: none;
  border-radius: 24px; padding: 8px 20px; font-size: .85rem; cursor: pointer;
}

.loading, .empty { text-align: center; color: #888; padding: 48px; }

.result-info { font-size: .85rem; color: #666; margin-bottom: 12px; }

.results-list { display: flex; flex-direction: column; }
.result-card {
  padding: 14px 0; border-bottom: 1px solid #f0f0f0; cursor: pointer;
}
.result-card:hover .result-title { color: var(--primary); }
.result-url { font-size: .78rem; color: #006621; margin-bottom: 2px; word-break: break-all; }
.result-title { font-size: 1.05rem; color: #1a0dab; font-weight: 500; margin-bottom: 4px; }
.result-snippet { font-size: .88rem; color: #444; line-height: 1.5; margin-bottom: 4px; }
.result-meta { display: flex; flex-wrap: wrap; gap: 8px; font-size: .8rem; color: #888; }
.source-tag { background: #e3f2fd; color: #1565c0; padding: 1px 8px; border-radius: 3px; }

.pagination { display: flex; justify-content: center; align-items: center; gap: 16px; margin-top: 24px; }
.page-info { color: #666; font-size: .9rem; }
.page-btn {
  padding: 8px 20px; border-radius: 8px; border: 1px solid #ddd;
  background: white; font-size: .88rem; cursor: pointer; color: #333;
}
.page-btn:disabled { opacity: .4; cursor: not-allowed; }
.page-btn:hover:not(:disabled) { background: #f5f5f5; }
</style>
