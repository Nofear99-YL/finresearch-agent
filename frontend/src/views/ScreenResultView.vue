<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useScreenStore } from '@/stores/screen'
import { screenStocks } from '@/api'
import type { ScreenRequest, ScreenResponse } from '@/types'
import ScreenResultTable from '@/components/ScreenResultTable.vue'
import DataSourceBadge from '@/components/DataSourceBadge.vue'
import TrendChart from '@/components/TrendChart.vue'

const store = useScreenStore()
const router = useRouter()
const loading = ref(false)

const resp = computed<ScreenResponse | null>(() => store.lastResponse)
const req = computed<ScreenRequest | null>(() => store.lastRequest)

function describeReq(r: ScreenRequest): string {
  const parts = [`市场: ${r.markets.join(',')}`, `周期: 近${r.period_years}年`]
  if (r.industry) parts.push(`行业: ${r.industry}`)
  for (const f of r.filters) {
    const label =
      { pe: 'PE', pb: 'PB', total_market_cap: '市值', revenue: '营收', revenue_growth: '营收增速', net_profit: '净利润', net_profit_growth: '净利增速', roe: 'ROE', gross_margin: '毛利率', net_margin: '净利率', debt_ratio: '资产负债率', operating_cash_flow: '经营现金流', free_cash_flow: '自由现金流', fundamental_score: '综合评分' }[f.field] || f.field
    const op = { gt: '>', gte: '≥', lt: '<', lte: '≤', eq: '=', neq: '≠', between: '∈' }[f.operator]
    parts.push(`${label} ${op} ${Array.isArray(f.value) ? f.value.join('~') : f.value}`)
  }
  return parts.join('；')
}

async function rerun() {
  if (!req.value) return
  loading.value = true
  try {
    const r = await screenStocks(req.value)
    store.setResult(req.value, r)
  } finally {
    loading.value = false
  }
}

const topItems = computed(() => (resp.value?.items ?? []).slice(0, 10))
const chartData = computed(() => ({
  labels: topItems.value.map((i) => i.name),
  scores: topItems.value.map((i) => i.fundamental_score),
  roe: topItems.value.map((i) => i.roe),
}))

const industryDist = computed(() => {
  const m = new Map<string, number>()
  for (const i of resp.value?.items ?? []) m.set(i.industry || '未知', (m.get(i.industry || '未知') ?? 0) + 1)
  return [...m.entries()].sort((a, b) => b[1] - a[1]).map(([name, value]) => ({ name, value }))
})
</script>

<template>
  <div class="page-container">
    <div class="head-row">
      <div>
        <h2 class="page-title">筛选结果</h2>
        <p v-if="req" class="muted">{{ describeReq(req) }}</p>
      </div>
      <div class="head-actions">
        <el-button @click="router.push('/')">修改条件</el-button>
        <el-button type="primary" :loading="loading" @click="rerun">重新计算</el-button>
      </div>
    </div>

    <el-empty v-if="!resp" description="暂无筛选结果，请先在首页设置条件" />

    <template v-else>
      <el-alert
        v-for="(note, i) in resp.notes"
        :key="i"
        :title="note"
        :type="note.includes('演示') ? 'warning' : 'info'"
        :closable="false"
        class="note-alert"
      />

      <div class="metric-strip">
        <div class="card metric-total">
          <div class="metric-value">{{ resp.total }}</div>
          <div class="metric-label muted">命中股票数</div>
        </div>
        <div class="card metric-total">
          <div class="metric-value">{{ resp.items[0]?.fundamental_score ?? '—' }}</div>
          <div class="metric-label muted">最高综合评分</div>
        </div>
        <div class="card metric-total">
          <div class="metric-value">{{ resp.computed_at }}</div>
          <div class="metric-label muted">计算时间</div>
        </div>
        <DataSourceBadge :source="resp.data_mode === 'mock' ? 'mock' : resp.data_mode" />
      </div>

      <div class="charts-grid">
        <div class="card">
          <h3 class="card-title">Top 10 综合评分 vs ROE</h3>
          <TrendChart
            :labels="chartData.labels"
            :series="[
              { name: '综合评分', type: 'bar', data: chartData.scores, color: '#1c5a45' },
              { name: 'ROE(%)', type: 'line', data: chartData.roe, color: '#b45309', yAxisIndex: 1 },
            ]"
            yName="评分"
            y2Name="ROE%"
          />
        </div>
        <div class="card">
          <h3 class="card-title">行业分布（命中数）</h3>
          <TrendChart
            :labels="industryDist.map((d) => d.name)"
            :series="[{ name: '数量', type: 'bar', data: industryDist.map((d) => d.value), color: '#0e7490' }]"
            yName="只数"
          />
        </div>
      </div>

      <div class="card">
        <h3 class="card-title">结果明细（{{ resp.total }} 只，可点击进入个股研究）</h3>
        <ScreenResultTable :items="resp.items" />
      </div>
    </template>
  </div>
</template>

<style scoped>
.head-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
.page-title {
  margin: 0 0 4px;
  color: var(--fr-green-dark);
}
.note-alert {
  margin-bottom: 10px;
}
.metric-strip {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
.metric-total {
  display: flex;
  flex-direction: column;
  padding: 12px 20px;
  min-width: 120px;
}
.metric-total .metric-value {
  font-size: 20px;
  font-weight: 700;
  color: var(--fr-green-dark);
}
.charts-grid {
  display: grid;
  grid-template-columns: 1.2fr 1fr;
  gap: 16px;
  margin-bottom: 16px;
}
@media (max-width: 900px) {
  .charts-grid { grid-template-columns: 1fr; }
}
</style>
