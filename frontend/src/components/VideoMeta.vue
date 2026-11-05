<script setup>
import { ref, computed, watch } from 'vue'
import Icon from './Icon.vue'
import { formatNumber } from '../utils/format.js'
const props = defineProps({ article: { type: Object, required: true }, cover: Boolean })
const broken = ref(false)
watch(
  () => props.article.thumbnail,
  () => {
    broken.value = false
  },
)
const duration = computed(() => {
  const value = props.article.duration
  if (/^\d+:\d{2}$/.test(value || '')) return value
  const seconds = Number(value)
  return seconds > 0
    ? `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`
    : ''
})
</script>
<template>
  <div v-if="article.content_kind === 'video'" class="video-meta" :class="{ 'with-cover': cover }">
    <div v-if="cover && article.thumbnail && !broken" class="video-cover">
      <img
        :src="article.thumbnail.startsWith('//') ? `https:${article.thumbnail}` : article.thumbnail"
        alt="视频封面"
        loading="lazy"
        referrerpolicy="no-referrer"
        @error="broken = true"
      /><span v-if="duration">{{ duration }}</span>
    </div>
    <div class="video-facts">
      <span><Icon name="play" :size="12" /> 视频</span
      ><span v-if="article.author">{{ article.author }}</span
      ><span v-if="!cover && duration">{{ duration }}</span
      ><span v-if="article.stats?.play != null">{{ formatNumber(article.stats.play) }} 播放</span
      ><span v-if="article.stats?.like != null">{{ formatNumber(article.stats.like) }} 赞</span>
    </div>
  </div>
</template>
