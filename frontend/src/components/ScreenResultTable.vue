<script setup lang="ts">
import { useRouter } from 'vue-router'
import type { ScreenResultItem } from '@/types'
import DataSourceBadge from './DataSourceBadge.vue'

defineProps<{
  items: ScreenResultItem[]
  loading?: boolean
}>()

const router = useRouter()

const columns = [
  { prop: 'name', label: '公司', sortable: true, width: 120 },
  { prop: 'code', label: '代码', sortable: true, width: 110 },
  { prop: 'industry', label: '行业', sortable: true, width: 100 },
  { prop: 'pe', label: 'PE(TTM)', sortable: true, align: 'right' },
  { prop: 'pb', label: 'PB', sortable: true, align: 'right' },
  { prop: 'total_market_cap', label: '市值(亿)', sortable: true, align: 'right' },
  { prop: 'revenue_growth', label: '营收增速(%)', sortable: true, align: 'right' },
  { prop: 'net_profit_growth', label: '净利增速(%)', sortable: true, align: 'right' },
  { prop: 'roe', label: 'ROE(%)', sortable: true, align: 'right' },
  { prop: 'gross_margin', label: '毛利率(%)', sortable: true, align: 'right' },
  { prop: 'debt_ratio', label: '负债率(%)', sortable: true, align: 'right' },
  { prop: 'operating_cash_flow', label: '经营现金流(亿)', sortable: true, align: 'right' },
  { prop: 'fundamental_score', label: '综合评分', sortable: true, align: 'right' },
]

function fmt(v: number | null): string {
  return v === null || v === undefined ? '—' : Number(v).toLocaleString('zh-CN', { maximumFractionDigits: 2 })
}

function openStock(row: ScreenResultItem) {
  router.push(`/stock/${row.code}`)
}
</script>

<template>
  <div>
    <el-table
      :data="items"
      v-loading="loading"
      stripe
      height="520"
      @row-click="openStock"
      class="screen-table"
    >
      <el-table-column
        v-for="col in columns"
        :key="col.prop"
        :prop="col.prop"
        :label="col.label"
        :sortable="col.sortable"
        :width="col.width"
        :align="(col.align as 'right' | undefined) || 'left'"
      >
        <template #default="{ row }">
          <span :class="{ 'is-null': row[col.prop] === null }">
            <template v-if="col.prop === 'name'">{{ row.name }}</template>
            <template v-else>{{ fmt(row[col.prop]) }}</template>
          </span>
        </template>
      </el-table-column>
    </el-table>
    <div class="table-footer">
      <DataSourceBadge source="mock" :data-date="items[0]?.data_date" />
      <span class="muted">点击行进入个股研究页；指标单位：金额=亿元，比率=百分数</span>
    </div>
  </div>
</template>

<style scoped>
.screen-table {
  cursor: pointer;
}
.is-null {
  color: #b6bcc4;
}
.table-footer {
  margin-top: 8px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
</style>
