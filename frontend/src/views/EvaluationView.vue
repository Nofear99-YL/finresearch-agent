<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getEvaluationCases, getEvaluationSummary, runEvaluations } from '@/api'
import type { EvaluationCaseView, EvaluationSummary } from '@/types'
import MetricCard from '@/components/MetricCard.vue'
import TrendChart from '@/components/TrendChart.vue'
import DataSourceBadge from '@/components/DataSourceBadge.vue'

const summary = ref<EvaluationSummary | null>(null)
const cases = ref<EvaluationCaseView[]>([])
const running = ref(false)
const loading = ref(false)

const categoryLabels: Record<string, string> = {
  stock_code_identification: '代码识别',
  company_name_identification: '公司名称识别',
  industry_identification: '行业识别',
  condition_parsing: '条件解析',
  comparison_task: '对比任务',
  financial_calculation: '财务计算',
  no_data: '无数据情况',
  ambiguous: '模糊问题',
  unsupported_request: '预测/交易请求',
}

async function load() {
  loading.value = true
  try {
    const [s, c] = await Promise.all([getEvaluationSummary(), getEvaluationCases()])
    summary.value = s
    cases.value = c.items
  } finally {
    loading.value = false
  }
}

async function run() {
  running.value = true
  try {
    summary.value = await runEvaluations()
    const c = await getEvaluationCases()
    cases.value = c.items
    ElMessage.success('评测完成')
  } finally {
    running.value = false
  }
}

onMounted(load)

const failureChart = computed(() => ({
  labels: Object.keys(summary.value?.failure_distribution ?? {}),
  series: [
    {
      name: '次数',
      type: 'bar' as const,
      data: Object.values(summary.value?.failure_distribution ?? {}),
      color: '#b3261e',
    },
  ],
}))

const categoryChart = computed(() => ({
  labels: Object.keys(summary.value?.category_counts ?? {}).map((k) => categoryLabels[k] || k),
  series: [
    {
      name: '用例数',
      type: 'bar' as const,
      data: Object.values(summary.value?.category_counts ?? {}),
      color: '#1c5a45',
    },
  ],
}))

const pct = (v: number) => `${Number(v).toFixed(1)}%`
</script>

<template>
  <div class="page-container">
    <div class="head-row">
      <div>
        <h2 class="page-title">评测中心</h2>
        <p class="muted">
          {{ summary?.total_cases ?? 0 }} 条示例任务覆盖 9 类场景（代码/名称/行业识别、条件解析、对比、财务计算、无数据、模糊、预测拦截）。
          评分基于确定性规则通道，未配置模型 Key 时同样可评测。
        </p>
      </div>
      <el-button type="primary" :loading="running" @click="run">运行全部评测</el-button>
    </div>

    <el-alert
      v-if="summary?.data_mode === 'mock'"
      type="warning"
      :closable="false"
      show-icon
      class="mock-note"
      title="当前评测基于演示数据（Mock）运行；接入真实数据源后指标含义相同但数据口径以官方披露为准。"
    />

    <div class="metric-grid">
      <MetricCard label="意图识别准确率" :value="pct(summary?.intent_accuracy ?? 0)" tone="good" :sub="`${summary?.executed_cases ?? 0}/${summary?.total_cases ?? 0} 已执行`" />
      <MetricCard label="条件解析准确率" :value="pct(summary?.condition_parse_accuracy ?? 0)" :sub="'筛选条件是否被正确结构化'" />
      <MetricCard label="工具调用成功率" :value="pct(summary?.tool_success_rate ?? 0)" tone="good" :sub="'数据源/工具无失败'" />
      <MetricCard label="财务计算通过率" :value="pct(summary?.calculation_pass_rate ?? 0)" tone="good" :sub="'计算与确定性重算一致'" />
      <MetricCard label="完整任务成功率" :value="pct(summary?.full_task_success_rate ?? 0)" :sub="'以上全部通过'" />
      <MetricCard label="平均执行时间" :value="`${Number(summary?.avg_duration_ms ?? 0).toFixed(0)} ms`" :sub="'单任务端到端'" />
    </div>

    <div class="charts-grid">
      <div class="card">
        <h3 class="card-title">失败原因分布</h3>
        <el-empty v-if="!Object.keys(failureChart.labels).length" description="暂无失败" :image-size="60" />
        <TrendChart v-else v-bind="failureChart" :height="240" yName="次数" />
      </div>
      <div class="card">
        <h3 class="card-title">用例类别分布</h3>
        <TrendChart v-bind="categoryChart" :height="240" yName="用例数" />
      </div>
    </div>

    <div class="card">
      <h3 class="card-title">
        用例明细（{{ cases.length }}）
        <DataSourceBadge :source="summary?.data_mode === 'mock' ? 'mock' : summary?.data_mode" />
      </h3>
      <el-table :data="cases" v-loading="loading" stripe max-height="560">
        <el-table-column prop="id" label="#" width="50" />
        <el-table-column prop="query" label="评测任务" min-width="280" show-overflow-tooltip />
        <el-table-column label="类别" width="140">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ categoryLabels[row.category] || row.category }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="期望意图" width="100">
          <template #default="{ row }">{{ row.expected_intent }}</template>
        </el-table-column>
        <el-table-column label="实际意图" width="100">
          <template #default="{ row }">
            {{ row.last_result?.actual_intent ?? '—' }}
          </template>
        </el-table-column>
        <el-table-column label="意图" width="70" align="center">
          <template #default="{ row }">
            <el-icon v-if="row.last_result" :color="row.last_result.intent_correct ? '#2f855a' : '#b3261e'">
              <component :is="row.last_result.intent_correct ? 'CircleCheck' : 'CircleClose'" />
            </el-icon>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="条件解析" width="80" align="center">
          <template #default="{ row }">
            <el-icon v-if="row.last_result" :color="row.last_result.condition_parse_correct ? '#2f855a' : '#b3261e'">
              <component :is="row.last_result.condition_parse_correct ? 'CircleCheck' : 'CircleClose'" />
            </el-icon>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="工具" width="70" align="center">
          <template #default="{ row }">
            <el-icon v-if="row.last_result" :color="row.last_result.tool_success ? '#2f855a' : '#b3261e'">
              <component :is="row.last_result.tool_success ? 'CircleCheck' : 'CircleClose'" />
            </el-icon>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="计算" width="70" align="center">
          <template #default="{ row }">
            <el-icon v-if="row.last_result" :color="row.last_result.calculation_correct ? '#2f855a' : '#b3261e'">
              <component :is="row.last_result.calculation_correct ? 'CircleCheck' : 'CircleClose'" />
            </el-icon>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="失败原因" min-width="160">
          <template #default="{ row }">
            <span v-if="row.last_result?.failure_reason" class="fail-reason">{{ row.last_result.failure_reason }}</span>
            <span v-else-if="row.last_result" class="ok-text">全部通过</span>
            <span v-else class="muted">未执行</span>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.page-title {
  color: var(--fr-green-dark);
  margin: 0 0 4px;
}
.head-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
}
.mock-note {
  margin: 12px 0;
}
.metric-grid {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 10px;
  margin: 16px 0;
}
.charts-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-bottom: 16px;
}
.fail-reason {
  color: var(--fr-danger);
  font-size: 12px;
}
.ok-text {
  color: #2f855a;
  font-size: 12px;
}
@media (max-width: 1100px) {
  .metric-grid { grid-template-columns: repeat(3, 1fr); }
  .charts-grid { grid-template-columns: 1fr; }
}
@media (max-width: 640px) {
  .metric-grid { grid-template-columns: repeat(2, 1fr); }
}
</style>
