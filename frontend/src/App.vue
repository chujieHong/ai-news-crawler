<script setup>
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Icon from './components/Icon.vue'
const route = useRoute()
const menuOpen = ref(false)
const navItems = [
  { path: '/', name: '概览' },
  { path: '/articles', name: '资讯' },
  { path: '/sources', name: '数据源' },
  { path: '/topics', name: '主题词' },
  { path: '/settings', name: '设置' },
]
watch(
  () => route.fullPath,
  () => {
    menuOpen.value = false
    document.title = `${route.meta.title || '概览'} · Crawler`
  },
  { immediate: true },
)
</script>
<template>
  <div class="app-layout">
    <a class="skip-link" href="#main">跳到主要内容</a>
    <header class="global-header">
      <nav class="global-nav" aria-label="主导航">
        <router-link to="/" class="brand" aria-label="Crawler 首页"
          ><Icon name="brand" :size="25" /><span>Crawler</span></router-link
        >
        <div class="nav-links" :class="{ 'is-open': menuOpen }" id="main-navigation">
          <router-link
            v-for="item in navItems"
            :key="item.path"
            :to="item.path"
            :class="{
              active: item.path === '/' ? route.path === '/' : route.path.startsWith(item.path),
            }"
            :aria-current="
              (item.path === '/' ? route.path === '/' : route.path.startsWith(item.path))
                ? 'page'
                : undefined
            "
            >{{ item.name }}</router-link
          >
        </div>
        <router-link to="/articles" class="nav-search" aria-label="搜索资讯"
          ><Icon name="search" :size="19"
        /></router-link>
        <button
          class="menu-toggle icon-button"
          :aria-expanded="menuOpen"
          aria-controls="main-navigation"
          :aria-label="menuOpen ? '关闭导航' : '打开导航'"
          @click="menuOpen = !menuOpen"
        >
          <Icon :name="menuOpen ? 'close' : 'menu'" />
        </button>
      </nav>
    </header>
    <main id="main" tabindex="-1"><router-view /></main>
    <footer class="global-footer">
      <div class="footer-inner">
        <router-link to="/" class="footer-brand"
          ><Icon name="brand" :size="18" /> Crawler</router-link
        >
        <p>让信息有序，让关注更专注。</p>
        <span>AI News Monitor</span>
      </div>
    </footer>
  </div>
</template>
