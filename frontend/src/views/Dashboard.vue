<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { getStats, getArticles, getSchedulerStatus, toggleScheduler } from '../api/index.js'

const router = useRouter()
const query = ref('')
const stats = ref(null)
const recentArticles = ref([])
const loading = ref(true)
const schedulerPaused = ref(false)
const schedulerLoading = ref(false)

onMounted(async () => {
  try {
    const [statsRes, articlesRes, schedRes] = await Promise.all([
      getStats(),
      getArticles({ page_size: 8 }),
      getSchedulerStatus().catch(() => null),
    ])
    stats.value = statsRes.data
    recentArticles.value = articlesRes.data.items || []
    if (schedRes?.data) {
      schedulerPaused.value = schedRes.data.paused
    }
  } catch (_) {
  } finally {
    loading.value = false
  }
})

async function toggleAutoCrawl() {
  schedulerLoading.value = true
  try {
    const res = await toggleScheduler()
    schedulerPaused.value = res.data.paused
  } catch (e) {
    alert('操作失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    schedulerLoading.value = false
  }
}

function doSearch() {
  const q = query.value.trim()
  if (!q) return
  router.push({ path: '/articles', query: { q } })
}
</script>

<template>
  <div class="search-home">
    <!-- 搜索区 -->
    <div class="hero">
      <h1 class="logo-text">Crawler Search</h1>
      <p class="subtitle">不间断抓取 · AI 理解 · 全文搜索</p>

      <form class="search-form" @submit.prevent="doSearch">
        <div class="search-box">
          <svg class="search-icon" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="11" cy="11" r="8" /><path d="m21 21-4.35-4.35" />
          </svg>
          <input
            v-model="query"
            type="text"
            class="search-input"
            placeholder="搜索已抓取的文章..."
            autofocus
          />
          <button type="submit" class="search-btn">搜索</button>
        </div>
      </form>

      <div class="quick-links">
        <router-link to="/articles" class="quick-link">浏览全部</router-link>
        <router-link to="/articles/search" class="quick-link">高级搜索</router-link>
        <router-link to="/sources" class="quick-link">数据源</router-link>
        <router-link to="/topics" class="quick-link">主题词</router-link>
        <router-link to="/settings" class="quick-link">设置</router-link>
      </div>
    </div>

    <!-- 统计 + 爬虫开关 -->
    <div class="stats-bar" v-if="stats">
      <div class="stat-item">
        <span class="stat-num">{{ stats.total_articles }}</span>
        <span class="stat-label">已索引文章</span>
      </div>
      <div class="stat-item">
        <span class="stat-num">{{ stats.today_articles }}</span>
        <span class="stat-label">今日新增</span>
      </div>
      <div class="stat-item">
        <span class="stat-num">{{ stats.sources?.length || 0 }}</span>
        <span class="stat-label">数据源</span>
      </div>
      <div class="stat-item toggle-item">
        <button
          class="crawl-toggle"
          :class="{ paused: schedulerPaused }"
          :disabled="schedulerLoading"
          @click="toggleAutoCrawl"
        >
          <span class="toggle-dot"></span>
          <span class="toggle-text">{{ schedulerPaused ? '已暂停' : '自动爬取中' }}</span>
        </button>
      </div>
    </div>

    <!-- 最近文章 -->
    <section class="recent-section" v-if="recentArticles.length">
      <h2>最近收录</h2>
      <div class="recent-list">
        <router-link
          v-for="a in recentArticles"
          :key="a.id"
          :to="`/articles/${a.id}`"
          class="recent-item"
        >
          <div class="recent-title">{{ a.title }}</div>
          <div class="recent-meta">
            <span class="source-tag">{{ a.source }}</span>
            <span v-if="a.published">{{ new Date(a.published).toLocaleDateString('zh-CN') }}</span>
          </div>
        </router-link>
      </div>
      <router-link to="/articles" class="more-link">查看更多 →</router-link>
    </section>
  </div>
</template>

<style scoped>
.search-home { max-width: 720px; margin: 0 auto; padding: 60px 24px 40px; }

.hero { text-align: center; margin-bottom: 48px; }
.logo-text { font-size: 2.5rem; font-weight: 800; color: var(--primary, #2563eb); margin: 0 0 8px; letter-spacing: -0.5px; }
.subtitle { color: #888; font-size: .95rem; margin-bottom: 32px; }

.search-form { max-width: 600px; margin: 0 auto; }
.search-box {
  display: flex; align-items: center;
  border: 2px solid #e0e0e0; border-radius: 50px;
  padding: 4px 4px 4px 20px;
  background: white; transition: border-color .2s, box-shadow .2s;
}
.search-box:focus-within { border-color: var(--primary); box-shadow: 0 0 0 3px rgba(37,99,235,.15); }
.search-icon { color: #999; flex-shrink: 0; }
.search-input {
  flex: 1; border: none; outline: none; padding: 12px 12px;
  font-size: 1rem; background: transparent;
}
.search-btn {
  background: var(--primary); color: white; border: none;
  border-radius: 50px; padding: 10px 28px; font-size: .95rem;
  cursor: pointer; font-weight: 500;
}
.search-btn:hover { opacity: .9; }

.quick-links { display: flex; gap: 16px; justify-content: center; margin-top: 16px; }
.quick-link { color: #666; font-size: .85rem; text-decoration: none; }
.quick-link:hover { color: var(--primary); }

.stats-bar {
  display: flex; justify-content: center; gap: 48px;
  margin-bottom: 48px; padding: 20px 0;
  border-top: 1px solid #eee; border-bottom: 1px solid #eee;
}
.stat-item { display: flex; flex-direction: column; align-items: center; }
.stat-num { font-size: 1.5rem; font-weight: 700; color: var(--primary); }
.stat-label { font-size: .8rem; color: #888; margin-top: 2px; }

.recent-section h2 { font-size: 1rem; color: #333; margin-bottom: 12px; }
.recent-list { display: flex; flex-direction: column; }
.recent-item {
  display: block; padding: 12px 0; text-decoration: none; color: inherit;
  border-bottom: 1px solid #f0f0f0;
}
.recent-item:hover .recent-title { color: var(--primary); }
.recent-title { font-size: .95rem; margin-bottom: 4px; }
.recent-meta { display: flex; gap: 12px; font-size: .78rem; color: #999; }
.source-tag { background: #e3f2fd; color: #1565c0; padding: 1px 8px; border-radius: 3px; }
.more-link { display: inline-block; margin-top: 12px; color: var(--primary); font-size: .85rem; text-decoration: none; }
.more-link:hover { text-decoration: underline; }

/* 爬虫开关 */
.toggle-item { justify-content: center; }
.crawl-toggle {
  display: flex; align-items: center; gap: 8px;
  padding: 8px 16px; border-radius: 24px; border: 2px solid #4caf50;
  background: #e8f5e9; cursor: pointer; font-size: .85rem;
  transition: all .2s; white-space: nowrap;
}
.crawl-toggle.paused { border-color: #bdbdbd; background: #f5f5f5; }
.crawl-toggle:disabled { opacity: .6; cursor: not-allowed; }
.crawl-toggle:hover:not(:disabled) { box-shadow: 0 1px 4px rgba(0,0,0,.1); }
.toggle-dot {
  width: 10px; height: 10px; border-radius: 50%;
  background: #4caf50; transition: background .2s;
}
.crawl-toggle.paused .toggle-dot { background: #9e9e9e; }
.toggle-text { font-weight: 500; color: #333; }
</style>
