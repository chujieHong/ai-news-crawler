<script setup>
import Icon from './Icon.vue'
defineProps({
  loading: Boolean,
  error: String,
  title: { type: String, default: '这里，等待新的发现。' },
  description: String,
})
defineEmits(['retry'])
</script>
<template>
  <div class="state-panel" :role="error ? 'alert' : 'status'" :aria-busy="loading">
    <span v-if="loading" class="spinner" aria-hidden="true"></span>
    <span v-else class="state-icon"><Icon :name="error ? 'alert' : 'inbox'" :size="28" /></span>
    <h2>{{ loading ? '正在整理信息…' : error ? '暂时无法加载' : title }}</h2>
    <p>{{ error || (loading ? '稍等片刻，内容即将呈现。' : description) }}</p>
    <button v-if="error" class="text-link" @click="$emit('retry')">
      重新加载 <Icon name="arrow" :size="16" />
    </button>
    <slot v-if="!loading && !error" />
  </div>
</template>
