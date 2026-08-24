<script setup>
import { ref, onMounted } from 'vue'
import { getTopics, addTopic, removeTopic } from '../api/index.js'

const topics = ref([])
const loading = ref(true)
const newTopic = ref('')
const submitting = ref(false)
const error = ref('')

onMounted(async () => {
  await loadTopics()
})

async function loadTopics() {
  loading.value = true
  try {
    const res = await getTopics()
    topics.value = res.data.topics || []
  } catch (e) {
    console.error(e)
    error.value = '加载主题词失败'
  } finally {
    loading.value = false
  }
}

async function handleAdd() {
  const topic = newTopic.value.trim()
  if (!topic) return
  submitting.value = true
  error.value = ''
  try {
    const res = await addTopic(topic)
    topics.value = res.data.topics || []
    newTopic.value = ''
  } catch (e) {
    error.value = '添加失败: ' + (e.response?.data?.detail || e.message)
  } finally {
    submitting.value = false
  }
}

async function handleRemove(topic) {
  if (!confirm(`确定要删除主题词「${topic}」吗？删除后爬虫不再收录相关内容。`)) return
  error.value = ''
  try {
    const res = await removeTopic(topic)
    topics.value = res.data.topics || []
  } catch (e) {
    error.value = '移除失败: ' + (e.response?.data?.detail || e.message)
  }
}
</script>

<template>
  <div class="topics-page">
    <header class="page-header">
      <h1>主题词管理</h1>
      <p class="subtitle">添加主题词后，爬虫会筛选与主题相关的新文章；删除主题词则不再收录相关内容。留空表示不按主题过滤。</p>
    </header>

    <!-- 添加主题词 -->
    <div class="add-section">
      <form class="add-form" @submit.prevent="handleAdd">
        <input
          v-model="newTopic"
          type="text"
          class="topic-input"
          placeholder="输入主题词，如：AI Agent、大模型、量子计算..."
          :disabled="submitting"
        />
        <button type="submit" class="add-btn" :disabled="submitting || !newTopic.trim()">
          {{ submitting ? '添加中...' : '添加' }}
        </button>
      </form>
      <p v-if="error" class="error-msg">{{ error }}</p>
    </div>

    <!-- 主题词列表 -->
    <div class="topic-list-section">
      <h2 class="section-title">已有主题词（{{ topics.length }}）</h2>

      <div v-if="loading" class="loading">加载中...</div>

      <div v-else-if="topics.length === 0" class="empty-state">
        <div class="empty-icon">🏷️</div>
        <p>暂无主题词，添加后爬虫将按主题筛选文章</p>
      </div>

      <div v-else class="topic-tags">
        <div v-for="topic in topics" :key="topic" class="topic-tag">
          <span class="topic-text">{{ topic }}</span>
          <button class="remove-btn" @click="handleRemove(topic)" title="移除">
            <svg viewBox="0 0 20 20" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M5 5l10 10M15 5l-10 10"/>
            </svg>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.topics-page { max-width: 720px; margin: 0 auto; padding: 24px; }

.page-header { margin-bottom: 28px; }
.page-header h1 { margin: 0 0 8px; font-size: 1.5rem; }
.subtitle { color: #888; font-size: .85rem; line-height: 1.5; }

/* 添加区域 */
.add-section { margin-bottom: 32px; }
.add-form { display: flex; gap: 10px; }
.topic-input {
  flex: 1; padding: 10px 14px; border: 2px solid var(--border, #e0e0e0);
  border-radius: 10px; font-size: .95rem; outline: none;
  transition: border-color .2s, box-shadow .2s;
}
.topic-input:focus { border-color: var(--primary); box-shadow: 0 0 0 3px rgba(37,99,235,.12); }
.topic-input:disabled { background: #f5f5f5; }

.add-btn {
  padding: 10px 24px; background: var(--primary); color: white;
  border: none; border-radius: 10px; font-size: .95rem; font-weight: 500;
  cursor: pointer; white-space: nowrap; transition: opacity .15s;
}
.add-btn:hover { opacity: .9; }
.add-btn:disabled { opacity: .5; cursor: not-allowed; }

.error-msg { color: #dc2626; font-size: .85rem; margin-top: 8px; }

/* 主题词列表 */
.section-title { font-size: 1rem; color: #333; margin-bottom: 16px; font-weight: 600; }

.loading { text-align: center; color: #888; padding: 48px; }

.empty-state {
  text-align: center; padding: 48px 24px; color: #999;
  border: 2px dashed #e0e0e0; border-radius: 16px;
}
.empty-icon { font-size: 2.5rem; margin-bottom: 12px; }
.empty-state p { font-size: .9rem; }

.topic-tags { display: flex; flex-wrap: wrap; gap: 10px; }
.topic-tag {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 6px 8px 6px 14px;
  background: #eff6ff; border: 1px solid #bfdbfe;
  border-radius: 20px; font-size: .9rem; color: #1e40af;
  transition: box-shadow .15s;
}
.topic-tag:hover { box-shadow: 0 1px 4px rgba(0,0,0,.08); }
.topic-text { max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.remove-btn {
  display: flex; align-items: center; justify-content: center;
  width: 22px; height: 22px; border: none; border-radius: 50%;
  background: transparent; color: #93c5fd; cursor: pointer;
  transition: all .15s; flex-shrink: 0;
}
.remove-btn:hover { background: #dc2626; color: white; }
</style>
