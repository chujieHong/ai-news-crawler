<script setup>
import { ref } from 'vue'
import { updateReading } from '../api/index.js'
import { errorMessage } from '../utils/format.js'
defineProps({ article: { type: Object, required: true }, showRead: Boolean })
const emit = defineEmits(['updated'])
const busy = ref(false)
const error = ref('')
async function change(id, values) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    emit('updated', (await updateReading(id, values)).data)
  } catch (e) {
    error.value = errorMessage(e, '未能保存阅读状态，请重试。')
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <div class="reading-controls">
    <div class="reading-buttons" aria-label="阅读管理">
      <button
        :class="{ selected: article.is_saved }"
        :aria-pressed="article.is_saved"
        :disabled="busy"
        @click="change(article.id, { is_saved: !article.is_saved })"
      >
        {{ article.is_saved ? '已收藏' : '收藏' }}
      </button>
      <button
        :class="{ selected: article.feedback === 'later' }"
        :aria-pressed="article.feedback === 'later'"
        :disabled="busy"
        @click="change(article.id, { feedback: article.feedback === 'later' ? '' : 'later' })"
      >
        {{ article.feedback === 'later' ? '已加入稍后读' : '稍后读' }}
      </button>
      <button
        v-if="showRead"
        :disabled="busy"
        @click="change(article.id, { is_read: !article.is_read })"
      >
        {{ article.is_read ? '标为未读' : '标为已读' }}
      </button>
      <button
        :disabled="busy"
        :aria-pressed="article.feedback === 'not_interested'"
        @click="
          change(article.id, {
            feedback: article.feedback === 'not_interested' ? '' : 'not_interested',
          })
        "
      >
        {{ article.feedback === 'not_interested' ? '恢复显示' : '不感兴趣' }}
      </button>
    </div>
    <p v-if="error" class="notice error" role="alert">{{ error }}</p>
  </div>
</template>
