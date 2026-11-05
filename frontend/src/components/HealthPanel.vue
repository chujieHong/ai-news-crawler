<script setup>
import { formatNumber, formatDate } from '../utils/format.js'
defineProps({ health: Object })
const statusNames = {
  success: '检查成功',
  partial: '部分处理失败',
  failed: '执行失败',
  running: '正在执行',
}
function date(value) {
  return value ? formatDate(`${value.replace(' ', 'T')}Z`, true) : '尚无记录'
}
</script>
<template>
  <section v-if="health" class="health-section" aria-labelledby="health-title">
    <header class="section-heading">
      <div>
        <span class="eyebrow">SYSTEM HEALTH</span>
        <h2 id="health-title">发现的进展，一目了然。</h2>
      </div>
      <router-link to="/sources" class="text-link">管理来源</router-link>
    </header>
    <div class="health-grid">
      <article v-for="source in health.sources" :key="source.name" class="health-card">
        <div class="panel-heading">
          <h3>{{ source.name }}</h3>
          <span
            class="badge"
            :class="{
              success: source.last_run?.status === 'success',
              'health-warning': ['failed', 'partial'].includes(source.last_run?.status),
            }"
            >{{
              !source.enabled ? '已停用' : statusNames[source.last_run?.status] || '尚未运行'
            }}</span
          >
        </div>
        <p>
          最近成功检查 <time>{{ date(source.last_success_at) }}</time>
        </p>
        <p>
          最近收录新内容 <time>{{ date(source.last_new_at) }}</time>
        </p>
        <div class="health-counts">
          <span
            >24 小时新增
            <strong>{{ formatNumber(source.summary_24h?.articles_new || 0) }}</strong></span
          ><span
            >待处理 <strong>{{ formatNumber(source.pending) }}</strong></span
          >
        </div>
        <p v-if="source.last_run" class="health-breakdown">
          本轮获取 {{ source.last_run.articles_fetched }} · 重复
          {{ source.last_run.articles_dup }} · 规则过滤 {{ source.last_run.articles_filtered }} ·
          相关性排除 {{ source.last_run.articles_rejected }}
        </p>
        <p v-if="source.last_run?.error_message" class="health-error">
          {{ source.last_run.error_message }}
        </p>
        <router-link
          :to="{ path: '/articles', query: { source: source.name, view: 'processing' } }"
          class="text-link caption"
          >查看待处理内容</router-link
        >
        <p v-if="source.retry_exhausted" class="health-error">
          {{ source.retry_exhausted }} 条已达到自动重试上限
        </p>
      </article>
    </div>
    <p class="help-note">
      没有新内容也可能是一次成功检查。待处理内容会在后续轮次继续处理；失败内容最多自动尝试 3 次。
    </p>
  </section>
</template>
