<script setup>
import { ref, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getArticle } from '../api/index.js'

const route = useRoute()
const router = useRouter()

const article = ref(null)
const loading = ref(true)

onMounted(async () => {
  try {
    const res = await getArticle(route.params.id)
    article.value = res.data
  } catch (e) {
    if (e.response?.status === 404) {
      alert('文章不存在')
      router.push('/articles')
    } else {
      console.error(e)
    }
  } finally {
    loading.value = false
  }
})

function goBack() {
  router.back()
}
</script>

<template>
  <div class="detail-page">
    <button class="back-btn" @click="goBack">← 返回</button>

    <div v-if="loading" class="loading">加载中...</div>

    <template v-else-if="article">
      <article class="article">
        <h1 class="title">{{ article.title }}</h1>

        <div class="meta">
          <span class="source-tag">{{ article.source }}</span>
          <span class="cat-tag">{{ article.category }}</span>
          <span v-if="article.author">作者: {{ article.author }}</span>
          <span v-if="article.published">{{ new Date(article.published).toLocaleString('zh-CN') }}</span>
          <span v-if="article.relevance_score" class="score">
            相关度 {{ (article.relevance_score * 100).toFixed(0) }}%
          </span>
        </div>

        <div v-if="article.keywords?.length" class="keywords">
          <span v-for="kw in article.keywords" :key="kw" class="kw-tag">{{ kw }}</span>
        </div>

        <div v-if="article.summary" class="summary-box">
          <h3>摘要</h3>
          <p>{{ article.summary }}</p>
        </div>

        <div v-if="article.content_text" class="content">
          <h3>正文</h3>
          <pre>{{ article.content_text }}</pre>
        </div>

        <div class="actions">
          <a :href="article.url" target="_blank" class="btn btn-primary">查看原文 →</a>
        </div>
      </article>
    </template>
  </div>
</template>

<style scoped>
.detail-page { max-width: 800px; margin: 0 auto; padding: 24px; }
.back-btn {
  background: none; border: none; color: #2563eb; cursor: pointer;
  font-size: .95rem; padding: 0; margin-bottom: 20px;
}
.back-btn:hover { text-decoration: underline; }
.loading { text-align: center; color: #888; padding: 48px; }

.article { background: var(--card-bg, #fff); border: 1px solid var(--border, #e0e0e0); border-radius: 12px; padding: 32px; }
.title { margin: 0 0 16px; font-size: 1.5rem; line-height: 1.4; }

.meta { display: flex; flex-wrap: wrap; gap: 10px; font-size: .85rem; color: #666; margin-bottom: 16px; }
.source-tag { background: #e3f2fd; color: #1565c0; padding: 2px 10px; border-radius: 4px; }
.cat-tag { background: #f3e5f5; color: #7b1fa2; padding: 2px 10px; border-radius: 4px; }

.keywords { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 20px; }
.kw-tag { background: #f5f5f5; padding: 4px 10px; border-radius: 6px; font-size: .82rem; color: #555; }

.summary-box {
  background: #f0f7ff; border-left: 4px solid #2563eb; border-radius: 0 8px 8px 0;
  padding: 16px 20px; margin-bottom: 24px;
}
.summary-box h3 { margin: 0 0 8px; font-size: .95rem; color: #2563eb; }
.summary-box p { margin: 0; line-height: 1.6; color: #333; }

.content h3 { font-size: 1rem; margin-bottom: 12px; color: #333; }
.content pre {
  background: #f9f9f9; border: 1px solid #eee; border-radius: 8px;
  padding: 16px; white-space: pre-wrap; word-break: break-word;
  line-height: 1.7; font-family: inherit; font-size: .92rem; color: #333;
}

.actions { margin-top: 24px; }
.btn {
  display: inline-block; padding: 10px 24px; border-radius: 8px;
  text-decoration: none; font-size: .9rem; font-weight: 500;
}
.btn-primary { background: #2563eb; color: white; }
</style>
