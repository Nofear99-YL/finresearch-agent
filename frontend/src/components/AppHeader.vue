<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useAppStore } from '@/stores/app'

const app = useAppStore()
const route = useRoute()

const navItems = [
  { path: '/', label: '智能检索' },
  { path: '/screen', label: '筛选结果' },
  { path: '/compare', label: '多股对比' },
  { path: '/trace', label: 'Agent 轨迹' },
  { path: '/evaluation', label: '评测中心' },
]

const dataModeLabel = computed(() => {
  const mode = app.health?.data_mode
  if (mode === 'mock') return '演示数据'
  if (mode === 'mixed') return '真实数据+演示兜底'
  return mode ?? '连接中…'
})
</script>

<template>
  <header class="header">
    <div class="header-inner">
      <router-link to="/" class="brand">
        <span class="brand-mark">FR</span>
        <span class="brand-text">
          <strong>FinResearch Agent</strong>
          <small>A 股基本面研究与智能检索</small>
        </span>
      </router-link>

      <nav class="nav">
        <router-link
          v-for="item in navItems"
          :key="item.path"
          :to="item.path"
          class="nav-link"
          :class="{ active: route.path === item.path }"
        >
          {{ item.label }}
        </router-link>
      </nav>

      <el-tag
        :type="app.health?.data_mode === 'mock' ? 'warning' : 'success'"
        size="small"
        effect="light"
        round
        class="mode-tag"
        :data-mock="app.health?.data_mode === 'mock'"
      >
        {{ dataModeLabel }}
      </el-tag>
    </div>
  </header>
</template>

<style scoped>
.header {
  background: var(--fr-green-dark);
  color: #fff;
  position: sticky;
  top: 0;
  z-index: 100;
  box-shadow: 0 1px 6px rgba(0, 0, 0, 0.15);
}
.header-inner {
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 16px;
  height: 56px;
  display: flex;
  align-items: center;
  gap: 24px;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  color: #fff;
}
.brand-mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 8px;
  background: var(--fr-green);
  color: #fff;
  font-weight: 700;
  font-size: 13px;
  letter-spacing: 0.5px;
}
.brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
}
.brand-text strong {
  font-size: 15px;
}
.brand-text small {
  font-size: 11px;
  color: #c3d3cb;
}
.nav {
  display: flex;
  gap: 4px;
  flex: 1;
}
.nav-link {
  color: #d5e2dc;
  padding: 6px 12px;
  border-radius: 6px;
  font-size: 14px;
}
.nav-link:hover {
  color: #fff;
  background: rgba(255, 255, 255, 0.08);
  text-decoration: none;
}
.nav-link.active {
  color: #fff;
  background: rgba(255, 255, 255, 0.14);
  font-weight: 600;
}
.mode-tag {
  flex-shrink: 0;
}
@media (max-width: 720px) {
  .brand-text small { display: none; }
  .nav { gap: 0; }
  .nav-link { padding: 6px 8px; font-size: 13px; }
  .mode-tag { display: none; }
}
</style>
