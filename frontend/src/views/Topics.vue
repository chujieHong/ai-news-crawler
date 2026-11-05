<script setup>
import { ref, onMounted } from 'vue'
import { getTopics, addTopic, removeTopic } from '../api/index.js'
import Icon from '../components/Icon.vue'
import StatePanel from '../components/StatePanel.vue'
import { errorMessage } from '../utils/format.js'
const topics = ref([]),
  loading = ref(true),
  newTopic = ref(''),
  submitting = ref(false),
  removing = ref('')
const loadError = ref(''),
  error = ref('')
async function load() {
  loading.value = true
  loadError.value = ''
  try {
    topics.value = (await getTopics()).data.topics || []
  } catch (e) {
    loadError.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}
onMounted(load)
async function handleAdd() {
  const topic = newTopic.value.trim()
  if (!topic) return
  submitting.value = true
  error.value = ''
  try {
    topics.value = (await addTopic(topic)).data.topics || []
    newTopic.value = ''
  } catch (e) {
    error.value = errorMessage(e, '添加失败，请重试。')
  } finally {
    submitting.value = false
  }
}
async function handleRemove(topic) {
  if (!window.confirm(`确定移除主题词「${topic}」？后续抓取将不再按该主题筛选。`)) return
  removing.value = topic
  error.value = ''
  try {
    topics.value = (await removeTopic(topic)).data.topics || []
  } catch (e) {
    error.value = errorMessage(e, '移除失败，请重试。')
  } finally {
    removing.value = ''
  }
}
</script>
<template>
  <div class="page-shell narrow">
    <header class="page-header">
      <span class="eyebrow">MADE FOR YOUR INTERESTS</span>
      <h1>关注，由你定义。</h1>
      <p class="page-description">从一个关键词开始，让值得关注的内容主动靠近。</p>
    </header>
    <section class="panel">
      <div class="panel-heading">
        <h2>添加你的兴趣</h2>
        <Icon name="topic" class="muted" :size="22" />
      </div>
      <form class="topic-add-form" @submit.prevent="handleAdd">
        <input
          v-model="newTopic"
          class="input"
          aria-label="新主题词"
          placeholder="例如：AI Agent、大模型、量子计算"
          :disabled="submitting || Boolean(loadError)"
          required
        /><button
          class="button primary"
          :disabled="submitting || !newTopic.trim() || Boolean(loadError)"
        >
          <Icon name="plus" :size="17" />{{ submitting ? '添加中…' : '添加' }}
        </button>
      </form>
      <p class="help-note">主题词会用于新内容的标题、标签和相关性筛选，保存后即时生效。</p>
      <p v-if="error" role="alert" class="notice error">{{ error }}</p>
    </section>
    <section class="panel">
      <div class="panel-heading">
        <h2>正在关注</h2>
        <span class="badge">{{ topics.length }} 个主题</span>
      </div>
      <StatePanel
        v-if="loading || loadError || !topics.length"
        :loading="loading"
        :error="loadError"
        title="给好奇心，一个方向。"
        description="还没有主题词。添加后，爬虫会按你的兴趣筛选内容。"
        @retry="load"
      />
      <div v-else class="topic-pills">
        <div v-for="topic in topics" :key="topic" class="topic-pill">
          <router-link :to="{ path: '/articles', query: { topic } }">{{ topic }}</router-link
          ><button
            class="icon-button"
            :disabled="Boolean(removing)"
            :aria-label="`移除主题词 ${topic}`"
            @click="handleRemove(topic)"
          >
            <Icon name="close" :size="13" />
          </button>
        </div>
      </div>
      <p class="help-note">移除主题词不会删除已收录的资讯。没有主题词时，将不按主题过滤。</p>
    </section>
  </div>
</template>
