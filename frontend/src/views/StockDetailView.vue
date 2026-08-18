<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { createAgentTask, getAgentTask, getAgentTrace, getAnnouncements, getFinancials, getStock } from '@/api'
import type { AgentStepInfo, AgentTaskInfo, AnnouncementItem, FinancialSummary } from '@/types'
import DataSourceBadge from '@/components/DataSourceBadge.vue'
import MetricCard from '@/components/MetricCard.vue'
import TrendChart from '@/components/TrendChart.vue'
import AnnouncementTable from '@/components/AnnouncementTable.vue'
import TraceTimeline from '@/components/TraceTimeline.vue'
import MarkdownView from '@/components/MarkdownView.vue'

const route = useRoute()
const code = computed(() => String(route.params.code))

const loading = ref(true)
const loadError = ref('')
const stock = ref<{ name: string; industry: string; market: string; code: string } | null>(null)
const price = ref<{ close: number; trade_date: string; change_pct: number; source: string } | null>(null)
const financials = ref<FinancialSummary | null>(null)
const announcements = ref<AnnouncementItem[]>([])
const annLoading = ref(false)

// AI 摘要（Agent 自动运行）
const aiTask = ref<AgentTaskInfo | null>(null)
const aiSteps = ref<AgentStepInfo[]>([])
const aiPolling = ref(false)

function fmt(v: number | null | undefined, digits = 2): string {
  return v === null || v === undefined ? '—' : Number(v).toLocaleString('zh-CN', { maximumFractionDigits: digits })
}

async function loadData() {
  loading.value = true
  loadError.value = ''
  try {
    const s = await getStock(code.value)
    stock.value = s.stock
    price.value = s.latest_price
    financials.value = await getFinancials(code.value, 5)
    annLoading.value = true
    getAnnouncements(code.value, { limit: 15 })
      .then((list) => (announcements.value = list))
      .finally(() => (annLoading.value = false))
    startAiSummary(s.stock.name)
  } catch (e) {
    loadError.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

async function startAiSummary(name: string) {
  aiPolling.value = true
  try {
    const task = await createAgentTask(`分析${name}（${code.value}）的基本面变化与近期公告`)
    aiTask.value = task
    // 轮询任务与轨迹
    const timer = setInterval(async () => {
      try {
        const t = await getAgentTask(task.id)
        aiTask.value = t
        const tr = await getAgentTrace(task.id)
        aiSteps.value = tr.steps
        if (t.status === 'succeeded' || t.status === 'failed') {
          clearInterval(timer)
          aiPolling.value = false
        }
      } catch {
        /* 轮询失败忽略 */
      }
    }, 1200)
  } catch {
    aiPolling.value = false
  }
}

onMounted(loadData)
watch(code, loadData)

const revenueChart = computed(() => ({
  labels: financials.value?.trends.slice().reverse().map((t) => t.label) ?? [],
  series: [
    { name: '营业收入(亿)', type: 'bar' as const, data: financials.value?.trends.slice().reverse().map((t) => t.revenue) ?? [], color: '#1c5a45' },
    { name: '净利润(亿)', type: 'line' as const, data: financials.value?.trends.slice().reverse().map((t) => t.net_profit) ?? [], color: '#b45309' },
    { name: '营收增速(%)', type: 'line' as const, data: financials.value?.trends.slice().reverse().map((t) => t.revenue_yoy) ?? [], color: '#2563eb', yAxisIndex: 1 },
  ],
}))

const profitabilityChart = computed(() => ({
  labels: financials.value?.trends.slice().reverse().map((t) => t.label) ?? [],
  series: [
    { name: 'ROE(%)', type: 'line' as const, data: financials.value?.trends.slice().reverse().map((t) => t.roe) ?? [], color: '#1c5a45' },
    { name: '毛利率(%)', type: 'line' as const, data: financials.value?.trends.slice().reverse().map((t) => t.gross_margin) ?? [], color: '#0e7490' },
    { name: '净利率(%)', type: 'line' as const, data: financials.value?.trends.slice().reverse().map((t) => t.net_margin) ?? [], color: '#7c3aed' },
  ],
}))

const healthChart = computed(() => ({
  labels: financials.value?.trends.slice().reverse().map((t) => t.label) ?? [],
  series: [
    { name: '资产负债率(%)', type: 'bar' as const, data: financials.value?.trends.slice().reverse().map((t) => t.debt_ratio) ?? [], color: '#b45309' },
    { name: '经营现金流(亿)', type: 'line' as const, data: financials.value?.trends.slice().reverse().map((t) => t.operating_cash_flow) ?? [], color: '#1c5a45' },
  ],
}))
</script>

<template>
  <div class="page-container">
    <el-skeleton v-if="loading && !stock" :rows="8" animated />

    <el-result v-else-if="loadError" icon="error" title="加载失败" :sub-title="loadError">
      <template #extra>
        <el-button type="primary" @click="loadData">重试</el-button>
      </template>
    </el-result>

    <template v-else>
      <div class="head-row">
        <div>
          <h2 class="stock-name">{{ stock?.name }}</h2>
          <div class="stock-meta muted">
            {{ stock?.code }} · {{ stock?.industry }} · {{ stock?.market }}市场
          </div>
        </div>
        <div class="head-right">
          <div v-if="price" class="price-box">
            <span class="price">{{ fmt(price.close) }}</span>
            <span class="muted">元 · {{ price.trade_date }}</span>
            <span
              class="chg"
              :class="(price.change_pct ?? 0) >= 0 ? 'up' : 'down'"
            >{{ (price.change_pct ?? 0) >= 0 ? '+' : '' }}{{ fmt(price.change_pct) }}%</span>
          </div>
          <DataSourceBadge :source="price?.source ?? financials?.data_mode ?? 'mock'" :data-date="financials?.data_date" />
        </div>
      </div>

      <el-alert
        v-if="financials?.warning"
        type="warning"
        :closable="false"
        :title="financials.warning"
        class="warn-banner"
      />

      <div class="metric-grid">
        <MetricCard label="PE(TTM)" :value="fmt(financials?.latest_valuation.pe_ttm)" />
        <MetricCard label="PB" :value="fmt(financials?.latest_valuation.pb)" />
        <MetricCard label="总市值" :value="`${fmt(financials?.latest_valuation.total_market_cap)} 亿`" />
        <MetricCard label="最新ROE" :value="`${fmt(financials?.trends[0]?.roe)}%`" />
        <MetricCard label="最新营收增速" :value="`${fmt(financials?.trends[0]?.revenue_yoy)}%`" />
        <MetricCard label="最新净利增速" :value="`${fmt(financials?.trends[0]?.net_profit_yoy)}%`" />
      </div>

      <div class="card">
        <h3 class="card-title">营收与净利润趋势（近 {{ financials?.trends.length ?? 0 }} 年）</h3>
        <TrendChart v-bind="revenueChart" :height="320" yName="亿元" y2Name="%" />
      </div>

      <div class="two-col">
        <div class="card">
          <h3 class="card-title">盈利能力趋势</h3>
          <TrendChart v-bind="profitabilityChart" :height="280" yName="%" />
        </div>
        <div class="card">
          <h3 class="card-title">偿债与现金流趋势</h3>
          <TrendChart v-bind="healthChart" :height="280" yName="%" y2Name="亿元" />
        </div>
      </div>

      <div class="card">
        <h3 class="card-title">最新季度（{{ financials?.latest_quarter?.label ?? '—' }}）与估值</h3>
        <div class="quarter-grid">
          <MetricCard label="单季营收" :value="`${fmt(financials?.latest_quarter?.revenue)} 亿`" />
          <MetricCard label="单季净利润" :value="`${fmt(financials?.latest_quarter?.net_profit)} 亿`" />
          <MetricCard label="单季ROE" :value="`${fmt(financials?.latest_quarter?.roe)}%`" />
          <MetricCard label="单季经营现金流" :value="`${fmt(financials?.latest_quarter?.operating_cash_flow)} 亿`" />
        </div>
      </div>

      <div class="card">
        <h3 class="card-title">近期公告与新闻</h3>
        <AnnouncementTable :items="announcements" :loading="annLoading" />
      </div>

      <div class="card">
        <h3 class="card-title">
          AI 基本面研究摘要
          <el-tag v-if="aiPolling" size="small" type="warning" effect="light" round>生成中…</el-tag>
          <el-tag v-else-if="aiTask?.status === 'succeeded'" size="small" type="success" effect="light" round>已完成</el-tag>
        </h3>
        <div v-if="aiTask?.report" class="ai-report">
          <MarkdownView :content="aiTask.report" />
          <div class="ai-foot">
            <DataSourceBadge :source="aiTask.data_mode" />
            <span class="muted">耗时 {{ aiTask.duration_ms }} ms</span>
          </div>
          <el-collapse v-if="aiSteps.length" class="ai-collapse">
            <el-collapse-item title="查看 Agent 执行轨迹" name="trace">
              <TraceTimeline :steps="aiSteps" />
            </el-collapse-item>
          </el-collapse>
        </div>
        <el-skeleton v-else-if="aiPolling" :rows="4" animated />
        <el-empty v-else description="摘要生成失败或已取消" :image-size="60" />
      </div>
    </template>
  </div>
</template>

<style scoped>
.head-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
.stock-name {
  margin: 0;
  color: var(--fr-green-dark);
  font-size: 24px;
}
.stock-meta {
  margin-top: 4px;
}
.head-right {
  text-align: right;
}
.price-box {
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.price {
  font-size: 28px;
  font-weight: 700;
  color: var(--fr-text);
}
.chg.up { color: #b3261e; }
.chg.down { color: #2f855a; }
.warn-banner {
  margin-bottom: 12px;
}
.metric-grid {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 10px;
  margin-bottom: 16px;
}
.two-col {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-bottom: 16px;
}
.quarter-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
}
.ai-report {
  max-height: 560px;
  overflow: auto;
  border: 1px solid var(--fr-gray-light);
  border-radius: 8px;
  padding: 8px 16px;
  background: #fcfbf7;
}
.ai-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 0;
  border-top: 1px dashed var(--fr-gray-light);
}
.ai-collapse {
  margin-top: 6px;
}
@media (max-width: 1000px) {
  .metric-grid { grid-template-columns: repeat(3, 1fr); }
  .two-col, .quarter-grid { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 640px) {
  .metric-grid, .quarter-grid { grid-template-columns: 1fr 1fr; }
}
</style>
