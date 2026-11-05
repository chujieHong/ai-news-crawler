<script setup>
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { getArticle, updateReading } from '../api/index.js'
import Icon from '../components/Icon.vue'
import ReadingActions from '../components/ReadingActions.vue'
import SummaryState from '../components/SummaryState.vue'
import VideoMeta from '../components/VideoMeta.vue'
import StatePanel from '../components/StatePanel.vue'
import { formatDate, hostname, errorMessage } from '../utils/format.js'
const route = useRoute()
const article = ref(null),
  loading = ref(true),
  error = ref('')
let requestId = 0
async function load() {
  const id = ++requestId
  loading.value = true
  error.value = ''
  try {
    const res = await getArticle(route.params.id)
    if (id === requestId) {
      article.value = res.data
      if (!article.value.is_read) {
        try {
          const updated = await updateReading(article.value.id, { is_read: true })
          if (id === requestId) article.value = updated.data
        } catch {
          /* Reading remains available if preference saving fails. */
        }
      }
    }
  } catch (e) {
    if (id === requestId)
      error.value =
        e.response?.status === 404 ? '这篇资讯已被移除，返回资讯列表继续浏览。' : errorMessage(e)
  } finally {
    if (id === requestId) loading.value = false
  }
}
watch(() => route.params.id, load, { immediate: true })
</script>
<template>
  <div class="page-shell reading-page">
    <router-link to="/articles" class="text-link back-link"
      ><Icon name="back" :size="16" /> 返回资讯</router-link
    >
    <StatePanel v-if="loading || error" :loading="loading" :error="error" @retry="load" />
    <article v-else-if="article" class="reading-panel">
      <header class="reading-header">
        <span class="eyebrow">TAKE A CLOSER LOOK</span
        ><span class="source-label">{{ article.source }}</span>
        <h1>{{ article.title || '未命名资讯' }}</h1>
        <div class="reading-meta">
          <span v-if="article.author">{{ article.author }}</span
          ><time>{{ formatDate(article.published || article.fetched_at, true) }}</time
          ><span v-if="article.category">{{ article.category }}</span
          ><span v-if="article.relevance_score != null"
            >相关度 {{ Math.round(article.relevance_score * 100) }}%</span
          >
        </div>
        <div v-if="article.keywords?.length" class="reading-keywords">
          <span v-for="keyword in article.keywords" :key="keyword" class="badge">{{
            keyword
          }}</span>
        </div>
      </header>
      <ReadingActions :article="article" show-read @updated="article = $event" /><VideoMeta
        :article="article"
        cover
      /><SummaryState :article="article" />
      <section v-if="article.summary" class="reading-summary">
        <h2><Icon name="sparkle" :size="17" /> {{ article.summary_label }}</h2>
        <p>{{ article.summary }}</p>
      </section>
      <section v-if="article.content_text" class="reading-content">
        <h2>{{ article.content_kind === 'video' ? '视频简介（非字幕）' : '来源正文' }}</h2>
        <pre>{{ article.content_text }}</pre>
      </section>
      <div class="reading-actions">
        <span>{{ hostname(article.url) }} · 内容来自原始来源</span
        ><a :href="article.url" target="_blank" rel="noopener noreferrer" class="button primary"
          >查看原文 <Icon name="external" :size="15"
        /></a>
      </div>
    </article>
  </div>
</template>
