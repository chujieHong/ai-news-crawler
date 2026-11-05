<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import {
  getStats,
  getArticles,
  getSources,
  getTopics,
  getHealth,
  getSchedulerStatus,
  toggleScheduler,
  triggerCrawl,
} from '../api/index.js'
import Icon from '../components/Icon.vue'
import ArticleCard from '../components/ArticleCard.vue'
import HealthPanel from '../components/HealthPanel.vue'
import StatePanel from '../components/StatePanel.vue'
import { formatNumber, formatDate, errorMessage } from '../utils/format.js'
const router = useRouter()
const query = ref(''),
  stats = ref(null),
  articles = ref([]),
  sources = ref([]),
  topics = ref([])
const loading = ref(true),
  refreshing = ref(false),
  error = ref(''),
  warning = ref('')
const health = ref(null),
  scheduler = ref(null),
  toggling = ref(false),
  starting = ref(false)
const actionError = ref(''),
  actionMessage = ref(''),
  checkedAt = ref(null)
let timer,
  disposed = false
const statusText = computed(() =>
  !scheduler.value || !scheduler.value.running
    ? '调度未运行'
    : scheduler.value.paused
      ? '自动抓取已暂停'
      : '自动抓取已开启',
)
async function load() {
  if (refreshing.value) return
  refreshing.value = true
  error.value = ''
  warning.value = ''
  const results = await Promise.allSettled([
    getStats(),
    getArticles({ page_size: 6 }),
    getSources(),
    getTopics(),
    getSchedulerStatus(),
    getHealth(),
  ])
  if (disposed) return
  if (results[0].status === 'fulfilled') stats.value = results[0].value.data
  if (results[1].status === 'fulfilled') articles.value = results[1].value.data.items || []
  else error.value = errorMessage(results[1].reason)
  if (results[2].status === 'fulfilled') sources.value = results[2].value.data.sources || []
  if (results[3].status === 'fulfilled') topics.value = results[3].value.data.topics || []
  if (results[4].status === 'fulfilled') scheduler.value = results[4].value.data
  else scheduler.value = null
  if (results[5].status === 'fulfilled') health.value = results[5].value.data
  if (results.every((result) => result.status === 'fulfilled'))
    checkedAt.value = new Date().toISOString()
  else warning.value = '部分信息未刷新成功，显示的可能是上次数据。'
  loading.value = false
  refreshing.value = false
}
onMounted(() => {
  load()
  timer = setInterval(load, 30000)
})
onBeforeUnmount(() => {
  disposed = true
  clearInterval(timer)
})
function search() {
  const q = query.value.trim()
  if (q) router.push({ path: '/articles', query: { q } })
}
async function toggle() {
  toggling.value = true
  actionError.value = ''
  try {
    await toggleScheduler()
    await load()
  } catch (e) {
    actionError.value = errorMessage(e, '无法更改抓取状态，请重试。')
  } finally {
    toggling.value = false
  }
}
async function crawl() {
  starting.value = true
  actionError.value = ''
  actionMessage.value = ''
  try {
    actionMessage.value = (await triggerCrawl()).data.message
    await load()
  } catch (e) {
    actionError.value = errorMessage(e, '无法启动抓取，请重试。')
  } finally {
    starting.value = false
  }
}
</script>
<template>
  <div class="home-page">
    <section class="home-hero daily-hero" aria-labelledby="hero-title">
      <div class="hero-halo" aria-hidden="true"></div>
      <div class="hero-copy">
        <span class="hero-kicker"><Icon name="sparkle" :size="15" /> 你的每日信息空间</span>
        <h1 id="hero-title">关注的内容，<span class="gradient-text">持续更新。</span></h1>
        <p class="hero-description">搜索、阅读、收藏，让每一次发现都有去处。</p>
        <form class="hero-search" role="search" @submit.prevent="search">
          <Icon name="search" :size="21" /><input
            v-model="query"
            aria-label="搜索已收录的资讯"
            placeholder="搜索你感兴趣的内容"
            type="search"
            required
          /><button class="button primary" type="submit">
            搜索 <Icon name="arrow" :size="17" />
          </button>
        </form>
        <div class="hero-topics" v-if="topics.length">
          <span>正在关注</span
          ><router-link
            v-for="topic in topics.slice(0, 4)"
            :key="topic"
            :to="{ path: '/articles', query: { topic } }"
            >{{ topic }} <Icon name="chevron" :size="11"
          /></router-link>
        </div>
      </div>
    </section>
    <div class="section-shell">
      <section class="overview-strip" aria-label="收录概况">
        <div class="overview-metric">
          <strong>{{ formatNumber(stats?.total_articles) }}</strong
          ><span>累计收录</span>
        </div>
        <div class="overview-metric">
          <strong>{{ formatNumber(stats?.today_articles) }}</strong
          ><span>今日新增</span>
        </div>
        <div class="overview-metric">
          <strong>{{ loading || error ? '—' : formatNumber(sources.length) }}</strong
          ><span>数据来源</span>
        </div>
        <div class="overview-status">
          <span
            :class="['live-label', { paused: scheduler?.paused, unavailable: !scheduler?.running }]"
            ><i class="status-dot"></i>{{ statusText }}</span
          ><button class="text-link" :disabled="!scheduler?.running || toggling" @click="toggle">
            {{ toggling ? '更新中…' : scheduler?.paused ? '恢复抓取' : '暂停抓取' }}
            <Icon name="chevron" :size="12" />
          </button>
        </div>
      </section>
      <div class="freshness-bar">
        <span
          >{{ checkedAt ? `全部信息更新于 ${formatDate(checkedAt, true)}` : '等待刷新完成' }} · 每
          30 秒刷新</span
        >
        <div>
          <button class="text-link" :disabled="refreshing" @click="load">
            {{ refreshing ? '刷新中…' : '刷新' }}</button
          ><button class="button secondary small" :disabled="starting" @click="crawl">
            {{ starting ? '启动中…' : '立即抓取' }}
          </button>
        </div>
      </div>
      <p v-if="warning" role="status" class="notice">{{ warning }}</p>
      <p v-if="actionError" role="alert" class="notice error">{{ actionError }}</p>
      <p v-if="actionMessage" role="status" class="notice success">{{ actionMessage }}</p>
      <section class="recent-section" aria-labelledby="recent-title">
        <header class="section-heading">
          <div>
            <span class="eyebrow">THE LATEST</span>
            <h2 id="recent-title">最近收录</h2>
          </div>
          <div class="reading-shortcuts">
            <router-link :to="{ path: '/articles', query: { view: 'saved' } }" class="text-link"
              >我的收藏</router-link
            ><router-link to="/articles" class="text-link"
              >浏览全部 <Icon name="chevron" :size="14"
            /></router-link>
          </div>
        </header>
        <StatePanel
          v-if="loading || error || !articles.length"
          :loading="loading"
          :error="error"
          description="添加数据源，开始收录你感兴趣的内容。"
          @retry="load"
          ><router-link to="/sources" class="text-link"
            >设置数据源 <Icon name="arrow" :size="16" /></router-link
        ></StatePanel>
        <div v-else class="article-grid">
          <ArticleCard
            v-for="(article, index) in articles"
            :key="article.id"
            :article="article"
            :index="index"
          />
        </div>
      </section>
      <HealthPanel :health="health" />
    </div>
  </div>
</template>
