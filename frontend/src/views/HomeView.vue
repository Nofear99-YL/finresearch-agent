<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAppStore } from '@/stores/app'
import NaturalLanguageBox from '@/components/NaturalLanguageBox.vue'
import FilterConditionEditor from '@/components/FilterConditionEditor.vue'

const app = useAppStore()
const router = useRouter()
const healthLoaded = ref(false)

onMounted(async () => {
  await app.loadHealth()
  healthLoaded.value = true
})

const quickLinks = [
  { to: '/compare', icon: '🆚', title: '多股对比', desc: '2-5 只股票 · 五维对比' },
  { to: '/trace', icon: '🧭', title: 'Agent 轨迹', desc: '查看任务执行过程' },
  { to: '/evaluation', icon: '📊', title: '评测中心', desc: '解析/计算/成功率' },
]
</script>

<template>
  <div class="page-container home">
    <section class="hero">
      <h1>FinResearch Agent</h1>
      <p class="sub">面向 A 股的基本面研究与智能检索系统 · 自然语言 → 结构化研究 → 数据驱动报告</p>
      <el-alert
        v-if="healthLoaded && app.health?.data_mode === 'mock'"
        type="warning"
        :closable="false"
        show-icon
        class="mock-banner"
        title="当前为演示数据模式（Mock）：无需任何 API Token 即可体验全部功能，所有数据均为确定性生成的示例数据，不代表真实市场。"
      />
      <el-alert
        v-else-if="healthLoaded && !app.backendOnline"
        type="error"
        :closable="false"
        show-icon
        title="后端未连接，请先启动：cd backend && .venv\Scripts\uvicorn app.main:app --reload"
      />
    </section>

    <div class="grid">
      <div class="card nl-card">
        <h2 class="card-title">🧠 自然语言研究</h2>
        <p class="muted intro">
          输入需求，Agent 将自动：解析意图 → 生成计划 → 检索数据 → 确定性计算 → 生成带数据依据的报告。模型不参与任何财务计算。
        </p>
        <NaturalLanguageBox />
      </div>

      <div class="card structured-card">
        <h2 class="card-title">🔧 结构化条件筛选</h2>
        <p class="muted intro">手动选择指标与阈值，由 Pandas 确定性计算，适合精确复现。</p>
        <FilterConditionEditor />
      </div>
    </div>

    <div class="quick-links">
      <div v-for="link in quickLinks" :key="link.to" class="card quick-card" @click="router.push(link.to)">
        <div class="quick-icon">{{ link.icon }}</div>
        <div>
          <div class="quick-title">{{ link.title }}</div>
          <div class="muted">{{ link.desc }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.home {
  padding-top: 24px;
}
.hero {
  text-align: center;
  padding: 28px 0 8px;
}
.hero h1 {
  margin: 0 0 8px;
  color: var(--fr-green-dark);
  font-size: 30px;
  letter-spacing: 1px;
}
.hero .sub {
  color: var(--fr-gray);
  margin: 0 0 18px;
}
.mock-banner {
  max-width: 760px;
  margin: 0 auto 20px;
  text-align: left;
}
.grid {
  display: grid;
  grid-template-columns: 1.1fr 1fr;
  gap: 16px;
  margin-top: 12px;
}
.intro {
  margin: 0 0 12px;
}
.quick-links {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-top: 16px;
}
.quick-card {
  display: flex;
  align-items: center;
  gap: 12px;
  cursor: pointer;
  transition: box-shadow 0.15s;
}
.quick-card:hover {
  box-shadow: 0 3px 10px rgba(20, 64, 47, 0.12);
}
.quick-icon {
  font-size: 26px;
}
.quick-title {
  font-weight: 600;
  color: var(--fr-green-dark);
}
@media (max-width: 900px) {
  .grid, .quick-links { grid-template-columns: 1fr; }
}
</style>
