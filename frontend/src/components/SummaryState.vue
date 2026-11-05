<script setup>
import { ref } from 'vue'
import { retryArticle } from '../api/index.js'
import { errorMessage } from '../utils/format.js'
const props = defineProps({ article: { type: Object, required: true } })
const busy = ref(false),
  message = ref(''),
  error = ref('')
const descriptions = {
  insufficient: '来源文字不足，暂无可用摘要。',
  unavailable: '摘要服务尚未配置，已保留来源内容。',
  invalid: '模型输出未通过质量检查，已隐藏。',
  failed: '摘要生成暂时失败，系统将有限次数重试。',
  pending: '内容已加入处理队列，等待下一次抓取处理。',
}
async function retry() {
  busy.value = true
  error.value = ''
  try {
    message.value = (await retryArticle(props.article.id)).data.message
  } catch (e) {
    error.value = errorMessage(e, '加入队列失败，请重试。')
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <div v-if="article.summary_status !== 'ready'" class="summary-state" role="status">
    <p>
      {{
        message ||
        (article.processing_state === 'failed'
          ? article.processing_attempts >= 3
            ? '已达到自动重试上限，可手动重新处理。'
            : '相关性处理失败，等待自动重试。'
          : descriptions[article.summary_status]) ||
        '暂无可用摘要。'
      }}
    </p>
    <p v-if="article.content_kind === 'video'">下方是视频简介，未获取视频字幕。</p>
    <button
      v-if="
        !message &&
        (article.processing_state === 'failed' ||
          ['failed', 'invalid', 'unavailable'].includes(article.summary_status))
      "
      class="text-link"
      :disabled="busy"
      @click="retry"
    >
      {{ busy ? '加入中…' : '重新处理' }}
    </button>
    <p v-if="error" class="notice error" role="alert">{{ error }}</p>
  </div>
</template>
