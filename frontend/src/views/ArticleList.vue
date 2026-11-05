<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  getArticles,
  searchArticles,
  getSources,
  getArticleTopics,
  batchDeleteArticles,
  deleteArticlesByTopic,
} from '../api/index.js'
import Icon from '../components/Icon.vue'
import ReadingActions from '../components/ReadingActions.vue'
import VideoMeta from '../components/VideoMeta.vue'
import StatePanel from '../components/StatePanel.vue'
import { formatDate, formatNumber, hostname, errorMessage } from '../utils/format.js'
const route = useRoute()
const router = useRouter()
const articles = ref([]),
  total = ref(0),
  sources = ref([]),
  topicGroups = ref([])
const query = ref(''),
  loading = ref(true),
  error = ref(''),
  metadataError = ref('')
const sidebarCollapsed = ref(true),
  deleteMode = ref(false),
  deleting = ref(false)
const checkedIds = ref(new Set()),
  checkedTopics = ref(new Set())
const page = computed(() => Math.max(1, Number.parseInt(route.query.page) || 1))
const searchTerm = computed(() => String(route.query.q || '').trim())
const selectedTopic = computed(() => String(route.query.topic || ''))
const sourceFilter = computed(() => String(route.query.source || ''))
const readingView = computed(() => String(route.query.view || 'all'))
const totalPages = computed(() => Math.ceil(total.value / 20))
const totalChecked = computed(() => checkedIds.value.size + checkedTopics.value.size)
const groupRefs = {}
let requestId = 0
async function loadMetadata() {
  metadataError.value = ''
  const results = await Promise.allSettled([getSources(), getArticleTopics()])
  if (results[0].status === 'fulfilled') sources.value = results[0].value.data.sources || []
  if (results[1].status === 'fulfilled') topicGroups.value = results[1].value.data.groups || []
  if (results.some((result) => result.status === 'rejected'))
    metadataError.value = '部分筛选项加载失败。'
}
async function loadArticles() {
  const id = ++requestId
  loading.value = true
  error.value = ''
  try {
    const params = {
      page: page.value,
      page_size: 20,
      source: sourceFilter.value || undefined,
      topic: selectedTopic.value || undefined,
      view: readingView.value,
    }
    const res = searchTerm.value
      ? await searchArticles(searchTerm.value, params)
      : await getArticles({
          ...params,
          source: sourceFilter.value || undefined,
          topic: selectedTopic.value || undefined,
        })
    if (id !== requestId) return
    articles.value = res.data.items || []
    total.value = res.data.total || 0
  } catch (e) {
    if (id === requestId) error.value = errorMessage(e)
  } finally {
    if (id === requestId) loading.value = false
  }
}
watch(
  () => route.query,
  () => {
    query.value = searchTerm.value
    checkedIds.value = new Set()
    loadArticles()
  },
  { immediate: true },
)
onMounted(loadMetadata)
function setFilters(changes) {
  const next = { ...route.query, ...changes }
  delete next.page
  for (const key of Object.keys(next))
    if (!next[key] || (key === 'view' && next[key] === 'all')) delete next[key]
  router.push({ path: '/articles', query: next })
}
function search() {
  setFilters({ q: query.value.trim() })
}
function selectTopic(topic) {
  setFilters({ topic: selectedTopic.value === topic ? '' : topic })
}
function selectSource(event) {
  setFilters({ source: event.target.value })
}
function selectView(event) {
  setFilters({ view: event.target.value })
}
function changePage(value) {
  router.push({ query: { ...route.query, page: String(value) } })
}
function toggleSet(target, value) {
  const next = new Set(target.value)
  next.has(value) ? next.delete(value) : next.add(value)
  target.value = next
}
function toggleArticle(id) {
  toggleSet(checkedIds, id)
}
function toggleTopic(topic) {
  toggleSet(checkedTopics, topic)
}
function toggleDeleteMode() {
  deleteMode.value = !deleteMode.value
  checkedIds.value = new Set()
  checkedTopics.value = new Set()
}
async function confirmDelete() {
  if (!totalChecked.value) return
  const details = [
    checkedIds.value.size ? `${checkedIds.value.size} 篇选中资讯` : '',
    checkedTopics.value.size ? `${checkedTopics.value.size} 个主题下的全部资讯` : '',
  ]
    .filter(Boolean)
    .join('及')
  if (!window.confirm(`确定删除${details}？此操作不可撤销。`)) return
  deleting.value = true
  error.value = ''
  try {
    for (const topic of checkedTopics.value) await deleteArticlesByTopic(topic)
    if (checkedIds.value.size) await batchDeleteArticles([...checkedIds.value])
    toggleDeleteMode()
    await Promise.all([loadArticles(), loadMetadata()])
  } catch (e) {
    error.value = errorMessage(e, '删除失败，请重试。')
  } finally {
    deleting.value = false
  }
}
function scrollToLetter(letter) {
  groupRefs[letter]?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
</script>
<template>
  <div class="page-shell library-page">
    <header class="page-header">
      <span class="eyebrow">YOUR READING SPACE</span>
      <h1>好内容，慢慢看。</h1>
      <p class="page-description">每一次收录，都是下一次发现的开始。</p>
    </header>
    <div class="library-layout">
      <aside class="topic-sidebar" :class="{ collapsed: sidebarCollapsed }" aria-label="主题分类">
        <div class="sidebar-heading">
          <h2>按主题探索</h2>
          <button
            class="sidebar-toggle text-link"
            :aria-expanded="!sidebarCollapsed"
            aria-controls="topic-navigation"
            @click="sidebarCollapsed = !sidebarCollapsed"
          >
            {{ sidebarCollapsed ? '展开' : '收起' }} <Icon name="menu" :size="15" />
          </button>
        </div>
        <div class="sidebar-content" id="topic-navigation">
          <button
            class="topic-choice"
            :class="{ active: !selectedTopic }"
            @click="setFilters({ topic: '', q: '' })"
          >
            <span>全部资讯</span><Icon name="chevron" :size="12" />
          </button>

          <nav class="alphabet-nav" aria-label="主题首字母">
            <button
              v-for="group in topicGroups"
              :key="group.letter"
              @click="scrollToLetter(group.letter)"
            >
              {{ group.letter }}
            </button>
          </nav>
          <div class="topic-groups">
            <div
              v-for="group in topicGroups"
              :key="group.letter"
              :ref="
                (el) => {
                  if (el) groupRefs[group.letter] = el
                }
              "
              class="topic-group"
            >
              <h3 class="group-letter">{{ group.letter }}</h3>
              <template v-for="item in group.topics" :key="item.topic">
                <div v-if="deleteMode" class="topic-delete-row">
                  <input
                    type="checkbox"
                    :id="`topic-${item.topic}`"
                    :checked="checkedTopics.has(item.topic)"
                    :disabled="deleting"
                    @change="toggleTopic(item.topic)"
                  /><label class="topic-choice" :for="`topic-${item.topic}`"
                    ><span>{{ item.topic }}</span
                    ><span class="topic-count">{{ item.count }}</span></label
                  >
                </div>
                <button
                  v-else
                  class="topic-choice"
                  :class="{ active: selectedTopic === item.topic }"
                  @click="selectTopic(item.topic)"
                >
                  <span>{{ item.topic }}</span
                  ><span class="topic-count">{{ item.count }}</span>
                </button>
              </template>
            </div>
          </div>
          <p v-if="!topicGroups.length" class="help-note">
            尚未设置主题。<router-link to="/topics" class="text-link">添加主题词</router-link>
          </p>
          <p v-if="metadataError" class="help-note" role="alert">
            {{ metadataError }} <button class="text-link" @click="loadMetadata">重试</button>
          </p>
        </div>
      </aside>
      <section class="library-main" aria-label="资讯列表">
        <div class="library-toolbar">
          <form class="library-search" role="search" @submit.prevent="search">
            <Icon name="search" :size="18" /><input
              v-model="query"
              type="search"
              aria-label="全文搜索资讯"
              placeholder="搜索全部资讯"
            /><button type="submit" class="button primary small">搜索</button>
          </form>
          <button class="button secondary" :disabled="deleting" @click="toggleDeleteMode">
            {{ deleteMode ? '取消' : '管理' }}
          </button>
        </div>
        <div class="reading-view">
          <label class="field"
            ><span>阅读视图</span
            ><select class="input" :value="readingView" aria-label="阅读视图" @change="selectView">
              <option value="all">全部内容</option>
              <option value="unread">未读</option>
              <option value="saved">我的收藏</option>
              <option value="later">稍后读</option>
              <option value="hidden">不感兴趣</option>
              <option value="processing">待处理与失败</option>
            </select></label
          >
        </div>
        <div class="filter-bar">
          <div class="filter-tags">
            <span class="muted caption">{{
              loading ? '正在加载…' : `${formatNumber(total)} 篇资讯`
            }}</span
            ><button
              v-if="searchTerm"
              class="filter-chip"
              @click="setFilters({ topic: '', q: '' })"
            >
              {{ searchTerm }} <Icon name="close" :size="12" /></button
            ><button v-if="selectedTopic" class="filter-chip" @click="selectTopic(selectedTopic)">
              {{ selectedTopic }} <Icon name="close" :size="12" />
            </button>
          </div>
          <select
            class="input"
            aria-label="筛选数据来源"
            :value="sourceFilter"
            @change="selectSource"
          >
            <option value="">全部来源</option>
            <option v-for="source in sources" :key="source.name" :value="source.name">
              {{ source.name }}
            </option>
          </select>
        </div>
        <div v-if="deleteMode" class="selection-bar">
          <span>已选 {{ checkedIds.size }} 篇资讯、{{ checkedTopics.size }} 个主题</span
          ><button
            class="button danger small"
            :disabled="!totalChecked || deleting"
            @click="confirmDelete"
          >
            <Icon name="trash" :size="14" />{{ deleting ? '删除中…' : '删除所选' }}
          </button>
        </div>
        <div class="results-list">
          <StatePanel
            v-if="loading || error || !articles.length"
            :loading="loading"
            :error="error"
            title="还没有找到相关内容。"
            :description="
              searchTerm ? '换一个关键词，或浏览全部资讯。' : '试试其他筛选条件，或等待下一次收录。'
            "
            @retry="loadArticles"
          />
          <template v-else
            ><article
              v-for="article in articles"
              :key="article.id"
              class="result-row"
              :class="{ checked: checkedIds.has(article.id) }"
            >
              <input
                v-if="deleteMode"
                type="checkbox"
                :aria-label="`选择资讯：${article.title}`"
                :checked="checkedIds.has(article.id)"
                :disabled="deleting"
                @change="toggleArticle(article.id)"
              />
              <div class="result-content">
                <component
                  :is="deleteMode ? 'div' : 'router-link'"
                  :to="deleteMode ? undefined : `/articles/${article.id}`"
                  class="result-body"
                >
                  <div class="result-top">
                    <span class="source-label">{{ article.source }}</span
                    ><span>{{ hostname(article.url) }}</span>
                  </div>
                  <VideoMeta :article="article" />
                  <h2>{{ article.title || '未命名资讯' }}</h2>
                  <p v-if="article.summary" class="result-summary">{{ article.summary }}</p>
                  <div class="result-meta">
                    <time>{{ formatDate(article.published || article.fetched_at) }}</time
                    ><span v-if="article.category">{{ article.category }}</span
                    ><span v-if="article.relevance_score != null"
                      >相关度 {{ Math.round(article.relevance_score * 100) }}%</span
                    ><span v-if="!deleteMode" class="read-link"
                      >阅读全文 <Icon name="chevron" :size="11"
                    /></span>
                  </div> </component
                ><ReadingActions
                  v-if="!deleteMode"
                  :article="article"
                  show-read
                  @updated="loadArticles"
                />
              </div></article
          ></template>
        </div>
        <nav v-if="totalPages > 1" class="pagination" aria-label="资讯分页">
          <button
            class="button secondary small"
            :disabled="page <= 1 || loading || deleting"
            @click="changePage(page - 1)"
          >
            <Icon name="back" :size="14" /> 上一页</button
          ><span>{{ page }} / {{ totalPages }}</span
          ><button
            class="button secondary small"
            :disabled="page >= totalPages || loading || deleting"
            @click="changePage(page + 1)"
          >
            下一页 <Icon name="arrow" :size="14" />
          </button>
        </nav>
      </section>
    </div>
  </div>
</template>
