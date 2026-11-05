import axios from 'axios'

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 15000,
})

// 可选：从 localStorage 读取 token
const token = sessionStorage.getItem('api_token') || localStorage.getItem('api_token')
if (token) {
  api.defaults.headers.common['Authorization'] = `Bearer ${token}`
}

export function setToken(token) {
  if (token) {
    sessionStorage.setItem('api_token', token)
    localStorage.removeItem('api_token')
    api.defaults.headers.common['Authorization'] = `Bearer ${token}`
  } else {
    sessionStorage.removeItem('api_token')
    localStorage.removeItem('api_token')
    delete api.defaults.headers.common['Authorization']
  }
}

// === 文章相关 ===
export function getArticles(params = {}) {
  return api.get('/articles', { params })
}

export function getArticle(id) {
  return api.get(`/articles/${id}`)
}

export function updateReading(id, changes) {
  return api.put(`/articles/${id}/preferences`, changes)
}

export function retryArticle(id) {
  return api.post(`/articles/${id}/retry`)
}

export function getHealth() {
  return api.get('/health')
}

export function searchArticles(q, params = {}) {
  return api.get('/articles/search', { params: { q, ...params } })
}

// === 文章主题分类 ===
export function getArticleTopics() {
  return api.get('/articles/topics')
}

// === 文章删除 ===
export function deleteArticle(id) {
  return api.delete(`/articles/${id}`)
}
export function batchDeleteArticles(ids) {
  return api.post('/articles/batch-delete', { ids })
}
export function deleteArticlesByTopic(topic) {
  return api.delete(`/articles/by-topic/${encodeURIComponent(topic)}`)
}

// === 数据源 ===
export function getSources() {
  return api.get('/sources')
}

export function addSource(source) {
  return api.post('/sources', { source })
}

export function removeSource(name) {
  return api.delete(`/sources/${encodeURIComponent(name)}`)
}

export function updateSourceFilter(name, filter) {
  return api.put(`/sources/${encodeURIComponent(name)}/filter`, { filter })
}

// === 统计 ===
export function getStats() {
  return api.get('/stats')
}

// === 手动触发抓取 ===
export function triggerCrawl() {
  return api.post('/crawl/run')
}

// === 调度器控制 ===
export function getSchedulerStatus() {
  return api.get('/scheduler/status')
}

export function toggleScheduler() {
  return api.post('/scheduler/toggle')
}

// === 设置 ===
export function getCrawlInterval() {
  return api.get('/settings/crawl-interval')
}

export function setCrawlInterval(minutes) {
  return api.put('/settings/crawl-interval', { minutes })
}

// === 主题词管理 ===
export function getTopics() {
  return api.get('/topics')
}

export function addTopic(topic) {
  return api.post('/topics', { topic })
}

export function removeTopic(topic) {
  return api.delete(`/topics/${encodeURIComponent(topic)}`)
}

export default api
