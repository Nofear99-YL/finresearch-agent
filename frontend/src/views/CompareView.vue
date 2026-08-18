<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { compareStocks, searchStocks } from '@/api'
import type { CompareResponse, StockInfo } from '@/types'
import DataSourceBadge from '@/components/DataSourceBadge.vue'
import RadarChart from '@/components/RadarChart.vue'
import TrendChart from '@/components/TrendChart.vue'

const loading = ref(false)
const resp = ref<CompareResponse | null>(null)
const candidates = ref<StockInfo[]>([])
const selected = ref<StockInfo[]>([])
const searching = ref(false)
const keyword = ref('')

async function search() {
  searching.value = true
  try {
    const r = await searchStocks({ keyword: keyword.value || undefined, page_size: 30 })
    candidates.value = r.items
  } finally {
    searching.value = false
  }
}

function toggle(stock: StockInfo) {
  const i = selected.value.findIndex((s) => s.code === stock.code)
  if (i >= 0) {
    selected.value.splice(i, 1)
  } else {
    if (selected.value.length >= 5) {
      ElMessage.warning('最多对比 5 只股票')
      return
    }
    selected.value.push(stock)
  }
}

function remove(stock: StockInfo) {
  selected.value = selected.value.filter((s) => s.code !== stock.code)
}

async function run() {
  if (selected.value.length < 2) {
    ElMessage.warning('请选择 2-5 只股票')
    return
  }
  loading.value = true
  try {
    resp.value = await compareStocks({ codes: selected.value.map((s) => s.code), period_years: 3 })
  } finally {
    loading.value = false
  }
}

/** 近三年 ROE 趋势对比（脚本内计算，避免模板空值问题） */
const trendChart = computed(() => {
  const r = resp.value
  if (!r || !r.rows.length) return { labels: [], series: [] as { name: string; type: 'line'; data: (number | null)[]; color?: string }[] }
  const first = r.trends[r.rows[0].code] ?? []
  const labels = first.slice().reverse().map((t) => t.label)
  const colors = ['#1c5a45', '#b45309', '#2563eb', '#7c3aed', '#0e7490']
  const series = r.rows.map((row, i) => ({
    name: row.name,
    type: 'line' as const,
    data: (r.trends[row.code] ?? []).slice().reverse().map((t) => t.roe),
    color: colors[i % 5],
  }))
  return { labels, series }
})

function fmt(v: number | string | null | undefined): string {
  if (v === null || v === undefined) return '—'
  if (typeof v === 'string') return v
  return Number(v).toLocaleString('zh-CN', { maximumFractionDigits: 2 })
}

/** 雷达图五维评分：组内归一化到 0-100；负债率越低越好（反转）。 */
const radarData = computed(() => {
  if (!resp.value) return { indicators: [], series: [] as { name: string; value: number[] }[] }
  const keys = ['pe', 'revenue_growth', 'roe', 'debt_ratio', 'operating_cash_flow'] as const
  const labels = ['估值能力', '成长能力', '盈利能力', '偿债能力', '现金流质量']
  const invert = [false, false, false, true, false]
  const series = resp.value.rows.map((r) => {
    const values = keys.map((k, i) => {
      const raw = Number(r[k as keyof typeof r] ?? NaN)
      if (Number.isNaN(raw)) return 0
      const group = resp.value!.rows
        .map((x) => Number(x[k as keyof typeof x] ?? NaN))
        .filter((v) => !Number.isNaN(v))
      const max = Math.max(...group, 0.0001)
      const min = Math.min(...group, 0)
      const normed = max > min ? ((raw - min) / (max - min)) * 100 : 50
      return invert[i] ? 100 - normed : normed
    })
    return { name: r.name, value: values }
  })
  return { indicators: labels.map((name) => ({ name, max: 100 })), series }
})
</script>

<template>
  <div class="page-container">
    <h2 class="page-title">多股对比</h2>
    <p class="muted">选择 2-5 只股票，统一采用近 3 年年报口径对比（金额=亿元，比率=百分数）。</p>

    <div class="card">
      <div class="picker-row">
        <el-input
          v-model="keyword"
          placeholder="搜索股票（名称/代码），如 茅台 / 600519"
          clearable
          style="width: 260px"
          @keyup.enter="search"
        />
        <el-button :loading="searching" @click="search">搜索</el-button>
        <span class="muted">已选 {{ selected.length }}/5</span>
      </div>

      <el-table v-if="candidates.length" :data="candidates" max-height="300" class="candidate-table">
        <el-table-column width="50">
          <template #default="{ row }">
            <el-checkbox
              :model-value="selected.some((s) => s.code === row.code)"
              @change="toggle(row)"
            />
          </template>
        </el-table-column>
        <el-table-column prop="name" label="名称" width="140" />
        <el-table-column prop="code" label="代码" width="120" />
        <el-table-column prop="industry" label="行业" width="130" />
        <el-table-column prop="market" label="市场" width="80" />
      </el-table>

      <div v-if="selected.length" class="selected-row">
        <el-tag
          v-for="s in selected"
          :key="s.code"
          closable
          effect="plain"
          class="selected-tag"
          @close="remove(s)"
        >
          {{ s.name }}（{{ s.code }}）
        </el-tag>
        <el-button type="primary" :loading="loading" @click="run">开始对比</el-button>
      </div>
    </div>

    <el-empty v-if="!resp && !loading" description="选择股票后点击「开始对比」" />

    <template v-if="resp">
      <el-alert
        v-for="(n, i) in resp.notes"
        :key="i"
        :title="n"
        :type="n.includes('演示') ? 'warning' : 'info'"
        :closable="false"
        class="note-alert"
      />

      <div class="card">
        <div class="card-head">
          <h3 class="card-title">五维对比雷达（组内归一化 0-100，负债率越低越好）</h3>
          <DataSourceBadge :source="resp.data_mode === 'mock' ? 'mock' : resp.data_mode" />
        </div>
        <RadarChart :indicators="radarData.indicators" :series="radarData.series" :height="360" />
      </div>

      <div class="card">
        <h3 class="card-title">对比明细表</h3>
        <el-table :data="resp.rows" stripe border>
          <el-table-column prop="name" label="公司" fixed width="110" />
          <el-table-column prop="code" label="代码" width="110" />
          <el-table-column label="PE(TTM)">
            <template #default="{ row }">{{ fmt(row.pe) }}</template>
          </el-table-column>
          <el-table-column label="PB">
            <template #default="{ row }">{{ fmt(row.pb) }}</template>
          </el-table-column>
          <el-table-column label="市值(亿)">
            <template #default="{ row }">{{ fmt(row.total_market_cap) }}</template>
          </el-table-column>
          <el-table-column label="营收增速(%)">
            <template #default="{ row }">{{ fmt(row.revenue_growth) }}</template>
          </el-table-column>
          <el-table-column label="净利增速(%)">
            <template #default="{ row }">{{ fmt(row.net_profit_growth) }}</template>
          </el-table-column>
          <el-table-column label="ROE(%)">
            <template #default="{ row }">{{ fmt(row.roe) }}</template>
          </el-table-column>
          <el-table-column label="毛利率(%)">
            <template #default="{ row }">{{ fmt(row.gross_margin) }}</template>
          </el-table-column>
          <el-table-column label="负债率(%)">
            <template #default="{ row }">{{ fmt(row.debt_ratio) }}</template>
          </el-table-column>
          <el-table-column label="经营现金流(亿)">
            <template #default="{ row }">{{ fmt(row.operating_cash_flow) }}</template>
          </el-table-column>
          <el-table-column label="现金流/净利">
            <template #default="{ row }">{{ fmt(row.ocf_to_net_profit) }}</template>
          </el-table-column>
        </el-table>
      </div>

      <div class="card" v-for="(dim, i) in resp.dimensions" :key="dim.dimension">
        <h3 class="card-title">{{ i + 1 }}. {{ dim.label }}（{{ dim.unit }}）</h3>
        <div class="dim-row">
          <div v-for="(v, k) in dim.metrics" :key="k" class="dim-cell">
            <div class="dim-name muted">{{ k.split('.')[1] }}</div>
            <div class="dim-val">{{ fmt(v) }}</div>
          </div>
        </div>
      </div>

      <div class="card">
        <h3 class="card-title">近三年趋势对比</h3>
        <TrendChart
          :labels="trendChart.labels"
          :series="trendChart.series"
          yName="ROE(%)"
        />
      </div>
    </template>
  </div>
</template>

<style scoped>
.page-title {
  color: var(--fr-green-dark);
  margin: 0 0 4px;
}
.picker-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.candidate-table {
  margin-bottom: 12px;
}
.selected-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.selected-tag {
  font-size: 13px;
}
.note-alert {
  margin-bottom: 10px;
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.dim-row {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}
.dim-cell {
  border: 1px solid var(--fr-gray-light);
  border-radius: 6px;
  padding: 8px 14px;
  min-width: 110px;
  background: #fcfbf7;
}
.dim-val {
  font-weight: 600;
  margin-top: 4px;
  font-variant-numeric: tabular-nums;
}
</style>
