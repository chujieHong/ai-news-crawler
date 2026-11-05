import { createRouter, createWebHistory } from 'vue-router'
import Dashboard from '../views/Dashboard.vue'
import ArticleList from '../views/ArticleList.vue'
import ArticleDetail from '../views/ArticleDetail.vue'
import Sources from '../views/Sources.vue'
import Topics from '../views/Topics.vue'
import Settings from '../views/Settings.vue'

const routes = [
  { path: '/', name: 'dashboard', component: Dashboard, meta: { title: '概览' } },
  { path: '/articles', name: 'articles', component: ArticleList, meta: { title: '文章列表' } },
  {
    path: '/articles/:id',
    name: 'article-detail',
    component: ArticleDetail,
    meta: { title: '文章详情' },
  },
  { path: '/sources', name: 'sources', component: Sources, meta: { title: '数据源' } },
  {
    path: '/sources/:name/settings',
    name: 'source-settings',
    component: () => import('../views/SourceSettings.vue'),
    meta: { title: '数据源设置' },
  },
  { path: '/topics', name: 'topics', component: Topics, meta: { title: '主题词' } },
  { path: '/settings', name: 'settings', component: Settings, meta: { title: '设置' } },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior(to, from, savedPosition) {
    if (savedPosition) return savedPosition
    if (to.path === from.path && to.query.page === from.query.page) return
    return { top: 0 }
  },
})

export default router
