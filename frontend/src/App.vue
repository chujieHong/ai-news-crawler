<script setup>
import { useRoute } from 'vue-router'

const route = useRoute()

const navItems = [
  { path: '/', name: '搜索' },
  { path: '/articles', name: '浏览' },
  { path: '/sources', name: '数据源' },
  { path: '/topics', name: '主题词' },
  { path: '/settings', name: '设置' },
]
</script>

<template>
  <div class="app-layout">
    <!-- 只在非首页显示导航栏（首页要干净像 Google） -->
    <nav class="nav-bar" v-if="route.path !== '/'">
      <div class="nav-inner">
        <router-link to="/" class="logo">Crawler Search</router-link>
        <div class="nav-links">
          <router-link
            v-for="item in navItems"
            :key="item.path"
            :to="item.path"
            class="nav-link"
            :class="{ active: route.path === item.path }"
          >
            {{ item.name }}
          </router-link>
        </div>
      </div>
    </nav>
    <main class="main-content" :class="{ 'no-nav': route.path === '/' }">
      <router-view />
    </main>
  </div>
</template>

<style>
:root {
  --primary: #2563eb;
  --bg: #f8f9fa;
  --card-bg: #ffffff;
  --border: #e5e7eb;
  --text: #1f2937;
  --text-secondary: #6b7280;
}

* { margin: 0; padding: 0; box-sizing: border-box; }
body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.6;
  -webkit-font-smoothing: antialiased;
}
a { color: inherit; }
</style>

<style scoped>
.app-layout { min-height: 100vh; }
.nav-bar {
  background: white; border-bottom: 1px solid var(--border);
  position: sticky; top: 0; z-index: 100;
}
.nav-inner {
  max-width: 1024px; margin: 0 auto; padding: 0 24px;
  display: flex; align-items: center; height: 56px; gap: 32px;
}
.logo { font-weight: 700; font-size: 1.05rem; text-decoration: none; color: var(--primary); white-space: nowrap; }
.nav-links { display: flex; gap: 4px; }
.nav-link {
  padding: 6px 14px; border-radius: 8px; text-decoration: none;
  font-size: .9rem; color: var(--text-secondary); transition: all .15s;
}
.nav-link:hover { background: #f3f4f6; color: var(--text); }
.nav-link.active { background: #eff6ff; color: var(--primary); font-weight: 500; }

.main-content { padding: 24px 0; }
.main-content.no-nav { padding: 0; }
</style>
