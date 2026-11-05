<script setup>
import { ref, watch } from 'vue'
import Icon from './Icon.vue'
import ReadingActions from './ReadingActions.vue'
import VideoMeta from './VideoMeta.vue'
import { formatDate } from '../utils/format.js'
const props = defineProps({
  article: { type: Object, required: true },
  index: { type: Number, default: 0 },
})
const item = ref({ ...props.article })
watch(
  () => props.article,
  (value) => {
    item.value = { ...value }
  },
)
</script>
<template>
  <article class="article-card">
    <router-link :to="`/articles/${item.id}`" class="article-card-link">
      <div class="article-card-top">
        <span class="source-label">{{ item.source }}</span
        ><span class="article-index">{{
          item.is_read ? '已读' : String(index + 1).padStart(2, '0')
        }}</span>
      </div>
      <VideoMeta :article="item" cover />
      <h3>{{ item.title || '未命名资讯' }}</h3>
      <p class="article-excerpt">
        {{
          item.summary ||
          (item.content_kind === 'video'
            ? '暂无可用简介摘要，打开查看来源信息。'
            : '暂无可用摘要，打开查看来源内容。')
        }}
      </p>
      <div class="article-card-bottom">
        <time>{{ formatDate(item.published || item.fetched_at) }}</time
        ><span class="round-arrow"><Icon name="arrow" :size="19" /></span>
      </div>
    </router-link>
    <ReadingActions :article="item" @updated="item = $event" />
  </article>
</template>
