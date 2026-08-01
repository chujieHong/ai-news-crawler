<script setup>
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { getArticles, searchArticles, getSources, getArticleTopics,
         batchDeleteArticles, deleteArticlesByTopic } from '../api/index.js'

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

// 侧边栏状态
const topicGroups = ref([])
const selectedTopic = ref(route.query.topic || '')
const sidebarCollapsed = ref(false)
const groupRefs = {}

// 删除模式状态
const deleteMode = ref(false)
const checkedIds = ref(new Set())
const checkedTopics = ref(new Set())
const deleting = ref(false)

const availableLetters = computed(() =>
  topicGroups.value.map(g => g.letter)
)

onMounted(async () => {
  await Promise.all([
    loadSources(),
    loadTopicGroups(),
  ])
  // 从 URL 恢复主题筛选
  if (route.query.topic) {
    selectedTopic.value = route.query.topic
  }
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

async function loadSources() {
  try {
    const res = await getSources()
    sources.value = res.data.sources || []
  } catch (_) {}
}

async function loadTopicGroups() {
  try {
    const res = await getArticleTopics()
    topicGroups.value = res.data.groups || []
  } catch (_) {
    topicGroups.value = []
  }
}

async function loadArticles() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize }
    if (sourceFilter.value) params.source = sourceFilter.value
    if (selectedTopic.value) params.topic = selectedTopic.value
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

function selectTopic(topic) {
  if (selectedTopic.value === topic) {
    // 取消选中
    selectedTopic.value = ''
    page.value = 1
    router.replace({ query: { ...route.query, topic: undefined, page: undefined } })
  } else {
    selectedTopic.value = topic
    page.value = 1
    router.replace({ query: { ...route.query, topic, page: '1' } })
  }
  loadArticles()
}

function scrollToLetter(letter) {
  const el = groupRefs[letter]
  if (el) {
    el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}

function setGroupRef(letter, el) {
  if (el) groupRefs[letter] = el
}

// ---- 删除相关 ----

function toggleDeleteMode() {
  deleteMode.value = !deleteMode.value
  if (!deleteMode.value) {
    checkedIds.value = new Set()
    checkedTopics.value = new Set()
  }
}

function toggleArticleCheck(id) {
  const next = new Set(checkedIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  checkedIds.value = next
}

function toggleTopicCheck(topic) {
  const next = new Set(checkedTopics.value)
  if (next.has(topic)) next.delete(topic)
  else next.add(topic)
  checkedTopics.value = next
}

const totalChecked = computed(() =>
  checkedIds.value.size + checkedTopics.value.size
)

async function confirmDelete() {
  const total = totalChecked.value
  if (total === 0) return
  if (!window.confirm(`确定删除 ${total} 篇文章？此操作不可撤销。`)) return

  deleting.value = true
  try {
    // 先按主题批量删除
    for (const topic of checkedTopics.value) {
      await deleteArticlesByTopic(topic)
    }
    // 再按 ID 批量删除
    if (checkedIds.value.size > 0) {
      await batchDeleteArticles([...checkedIds.value])
    }
    // 退出删除模式并刷新
    deleteMode.value = false
    checkedIds.value = new Set()
    checkedTopics.value = new Set()
    await Promise.all([loadArticles(), loadTopicGroups()])
  } catch (e) {
    console.error(e)
    alert('删除失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    deleting.value = false
  }
}

function handleSearch() {
  page.value = 1
  const q = query.value.trim()
  router.replace({ query: { ...(q ? { q } : {}), page: '1' } })
  doSearch()
}

const totalPages = () => Math.ceil(total.value / pageSize)

// 当前活跃的主题词的总文章数
const activeTopicCount = computed(() => {
  if (!selectedTopic.value) return null
  for (const g of topicGroups.value) {
    for (const t of g.topics) {
      if (t.topic === selectedTopic.value) return t.count
    }
  }
  return null
})
</script>

<template>
  <div class="search-results-page">
    <!-- 左侧侧边栏 -->
    <aside class="topic-sidebar" :class="{ collapsed: sidebarCollapsed }">
      <button class="sidebar-toggle" @click="sidebarCollapsed = !sidebarCollapsed"
        :title="sidebarCollapsed ? '展开分类' : '收起分类'">
        {{ sidebarCollapsed ? '☰' : '✕' }}
      </button>

      <div class="sidebar-content">
        <!-- 字母快速导航 -->
        <nav class="alphabet-nav" v-if="availableLetters.length > 0">
          <button
            v-for="letter in availableLetters"
            :key="letter"
            class="letter-btn"
            @click="scrollToLetter(letter)"
          >{{ letter }}</button>
        </nav>

        <!-- 主题词分组列表 -->
        <div class="topic-groups">
          <p class="no-topics" v-if="topicGroups.length === 0">暂无主题词</p>
          <div
            v-for="group in topicGroups"
            :key="group.letter"
            :ref="el => setGroupRef(group.letter, el)"
            class="topic-group"
          >
            <h3 class="group-letter">{{ group.letter }}</h3>
            <ul class="topic-list">
              <li
                v-for="t in group.topics"
                :key="t.topic"
                class="topic-item"
                :class="{ active: selectedTopic === t.topic, 'delete-mode': deleteMode, 'checked': checkedTopics.has(t.topic) }"
              >
                <label class="topic-check" v-if="deleteMode" @click.stop>
                  <input
                    type="checkbox"
                    :checked="checkedTopics.has(t.topic)"
                    @change="toggleTopicCheck(t.topic)"
                  />
                </label>
                <span class="topic-name" @click="deleteMode ? toggleTopicCheck(t.topic) : selectTopic(t.topic)">{{ t.topic }}</span>
                <span class="topic-count">{{ t.count }}</span>
              </li>
            </ul>
          </div>
        </div>
      </div>
    </aside>

    <!-- 右侧主内容区 -->
    <section class="content-area">
      <!-- 顶部搜索栏 -->
      <div class="top-bar">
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
        <button
          class="delete-mode-btn"
          :class="{ active: deleteMode }"
          @click="toggleDeleteMode"
          :title="deleteMode ? '退出删除模式' : '进入删除模式'"
        >{{ deleteMode ? '取消' : '🗑 删除' }}</button>
        <button
          v-if="deleteMode"
          class="confirm-delete-btn"
          :disabled="totalChecked === 0 || deleting"
          @click="confirmDelete"
        >{{ deleting ? '删除中...' : `✓ 确认删除 (${totalChecked})` }}</button>
      </div>

      <!-- 当前筛选指示器 -->
      <div class="active-filter" v-if="selectedTopic">
        <span class="filter-label">当前分类:</span>
        <span class="filter-tag">
          {{ selectedTopic }}
          <span v-if="activeTopicCount !== null">({{ activeTopicCount }}篇)</span>
          <button class="filter-clear" @click="selectTopic(selectedTopic)" title="清除筛选">×</button>
        </span>
      </div>

      <div v-if="loading" class="loading">加载中...</div>

      <template v-else>
        <!-- 统计 -->
        <div class="result-info" v-if="route.query.q">
          找到约 <strong>{{ total }}</strong> 条结果
          <span v-if="route.query.q"> — 搜索 "{{ route.query.q }}"</span>
        </div>
        <div class="result-info" v-else>
          共 <strong>{{ total }}</strong> 篇文章
          <span v-if="selectedTopic">（分类: {{ selectedTopic }}）</span>
        </div>

        <div v-if="articles.length === 0" class="empty">
          <p v-if="route.query.q">没有找到 "{{ route.query.q }}" 的相关结果</p>
          <p v-else-if="selectedTopic">"{{ selectedTopic }}" 分类下暂无文章</p>
          <p v-else>暂无文章，请先运行抓取</p>
        </div>

        <div class="results-list">
          <div
            v-for="a in articles"
            :key="a.id"
            class="result-card"
            :class="{ 'delete-mode': deleteMode, 'checked': checkedIds.has(a.id) }"
            @click="deleteMode ? toggleArticleCheck(a.id) : router.push(`/articles/${a.id}`)"
          >
            <label class="article-check" v-if="deleteMode" @click.stop>
              <input
                type="checkbox"
                :checked="checkedIds.has(a.id)"
                @change="toggleArticleCheck(a.id)"
              />
            </label>
            <div class="result-body">
            <div class="result-url">{{ a.url?.slice(0, 80) }}</div>
            <div class="result-title">{{ a.title || '(无标题)' }}</div>
            <div class="result-snippet" v-if="a.summary">{{ a.summary.slice(0, 250) }}</div>
            <div class="result-meta">
              <span class="source-tag">{{ a.source }}</span>
              <span v-if="a.category">{{ a.category }}</span>
              <span v-if="a.published">{{ new Date(a.published).toLocaleDateString('zh-CN') }}</span>
              <span v-if="a.relevance_score">相关度 {{ (a.relevance_score * 100).toFixed(0) }}%</span>
            </div>
            </div> <!-- .result-body -->
          </div>
        </div>

        <!-- 分页 -->
        <div class="pagination" v-if="totalPages() > 1">
          <button :disabled="page <= 1" @click="page--" class="page-btn">← 上一页</button>
          <span class="page-info">{{ page }} / {{ totalPages() }}</span>
          <button :disabled="page >= totalPages()" @click="page++" class="page-btn">下一页 →</button>
        </div>
      </template>
    </section>
  </div>
</template>

<style scoped>
.search-results-page {
  display: flex;
  gap: 0;
  max-width: 1240px;
  margin: 0 auto;
  padding: 0 8px 40px;
  align-items: flex-start;
  min-height: calc(100vh - 80px);
}

/* ====== 侧边栏 ====== */
.topic-sidebar {
  width: 240px;
  flex-shrink: 0;
  position: sticky;
  top: 72px;
  max-height: calc(100vh - 88px);
  overflow-y: auto;
  border-right: 1px solid #eee;
  padding: 12px 16px 16px;
  background: #fafbfc;
  border-radius: 0 0 0 12px;
}
.sidebar-content {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.sidebar-toggle {
  display: none;
  background: none; border: none; font-size: 1.1rem;
  cursor: pointer; padding: 4px 8px; color: #666;
}

/* 字母快速导航 */
.alphabet-nav {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
}
.letter-btn {
  width: 24px; height: 24px;
  border: none; border-radius: 4px;
  background: transparent;
  font-size: .72rem; font-weight: 600;
  color: #2563eb;
  cursor: pointer;
  transition: background .15s;
}
.letter-btn:hover { background: #dbeafe; }

/* 主题词分组 */
.topic-groups {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.no-topics {
  font-size: .82rem; color: #999; text-align: center; padding: 24px 0;
}
.topic-group {
  margin-bottom: 2px;
}
.group-letter {
  font-size: .7rem;
  font-weight: 700;
  color: #999;
  text-transform: uppercase;
  margin: 6px 0 4px 0;
  padding-left: 2px;
}
.topic-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.topic-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6px 8px;
  border-radius: 6px;
  cursor: pointer;
  transition: background .12s;
  font-size: .85rem;
  gap: 4px;
}
.topic-item:hover { background: #e8f0fe; }
.topic-item.active {
  background: #2563eb;
  color: white;
}
.topic-item.active .topic-count {
  background: rgba(255,255,255,.25);
  color: white;
}
.topic-item.delete-mode:hover { background: #fef2f2; }
.topic-item.checked { background: #fee2e2; }
.topic-check {
  display: flex; align-items: center; flex-shrink: 0;
}
.topic-check input[type="checkbox"] {
  width: 14px; height: 14px; cursor: pointer; accent-color: #dc2626;
}
.topic-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}
.topic-count {
  font-size: .72rem;
  color: #888;
  background: #f0f0f0;
  padding: 1px 7px;
  border-radius: 10px;
  font-weight: 500;
  min-width: 20px;
  text-align: center;
  flex-shrink: 0;
}

/* ====== 主内容区 ====== */
.content-area {
  flex: 1;
  min-width: 0;
  padding: 16px 24px 40px;
}

/* 当前筛选指示器 */
.active-filter {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
  font-size: .85rem;
  color: #555;
}
.filter-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: #eff6ff;
  color: #2563eb;
  padding: 4px 12px;
  border-radius: 16px;
  font-weight: 500;
}
.filter-clear {
  background: none; border: none;
  color: #2563eb; font-size: 1.1rem;
  cursor: pointer; padding: 0; line-height: 1;
}
.filter-clear:hover { color: #dc2626; }

/* 顶部搜索栏 */
.top-bar {
  display: flex; align-items: center; gap: 8px;
  padding-bottom: 12px; margin-bottom: 12px; flex-wrap: wrap;
}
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

/* 删除模式按钮 */
.delete-mode-btn {
  padding: 8px 16px; border: 1px solid #ddd; border-radius: 8px;
  background: white; font-size: .85rem; cursor: pointer; white-space: nowrap;
  transition: all .15s;
}
.delete-mode-btn:hover { background: #fef2f2; border-color: #fca5a5; color: #dc2626; }
.delete-mode-btn.active { background: #fef2f2; border-color: #dc2626; color: #dc2626; }

.confirm-delete-btn {
  padding: 8px 18px; background: #dc2626; color: white; border: none;
  border-radius: 8px; font-size: .85rem; cursor: pointer; white-space: nowrap;
  font-weight: 500; transition: opacity .15s;
}
.confirm-delete-btn:hover { opacity: .9; }
.confirm-delete-btn:disabled { opacity: .4; cursor: not-allowed; }

.loading, .empty { text-align: center; color: #888; padding: 48px; }

.result-info { font-size: .85rem; color: #666; margin-bottom: 12px; }

.results-list { display: flex; flex-direction: column; }
.result-card {
  padding: 14px 0; border-bottom: 1px solid #f0f0f0; cursor: pointer;
  display: flex; gap: 10px; align-items: flex-start;
}
.result-card.delete-mode { cursor: pointer; border-radius: 6px; padding-left: 4px; }
.result-card.delete-mode:hover { background: #fef2f2; }
.result-card.checked { background: #fee2e2; }
.article-check {
  display: flex; align-items: center; padding-top: 2px; flex-shrink: 0;
}
.article-check input[type="checkbox"] { width: 16px; height: 16px; cursor: pointer; accent-color: #dc2626; }
.result-card .result-body { flex: 1; min-width: 0; }
.result-card:hover .result-title { color: var(--primary); }
.result-card.delete-mode:hover .result-title,
.result-card.checked .result-title { color: #b91c1c; }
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

/* ====== 移动端适配 ====== */
@media (max-width: 768px) {
  .search-results-page {
    flex-direction: column;
    padding: 0 8px 40px;
  }
  .topic-sidebar {
    width: 100%;
    position: static;
    max-height: none;
    border-right: none;
    border-bottom: 1px solid #eee;
    border-radius: 0;
    padding: 8px 12px;
  }
  .topic-sidebar.collapsed .sidebar-content {
    display: none;
  }
  .topic-sidebar:not(.collapsed) .sidebar-content {
    max-height: 50vh;
    overflow-y: auto;
  }
  .sidebar-toggle {
    display: block;
    width: 100%;
    text-align: left;
  }
  .content-area {
    padding: 12px 8px 40px;
  }
  .alphabet-nav {
    justify-content: center;
  }
}
</style>
