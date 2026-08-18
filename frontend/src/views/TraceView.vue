<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getAgentTask, getAgentTrace, listRecentTasks } from '@/api'
import type { AgentStepInfo, AgentTaskInfo } from '@/types'
import TraceTimeline from '@/components/TraceTimeline.vue'
import MarkdownView from '@/components/MarkdownView.vue'
import DataSourceBadge from '@/components/DataSourceBadge.vue'
import NaturalLanguageBox from '@/components/NaturalLanguageBox.vue'

const route = useRoute()
const router = useRouter()

const tasks = ref<AgentTaskInfo[]>([])
const total = ref(0)
const page = ref(1)
const loadingList = ref(false)

const taskId = computed(() => (route.params.taskId as string) || null)
const task = ref<AgentTaskInfo | null>(null)
const steps = ref<AgentStepInfo[]>([])
const detailLoading = ref(false)
const polling = ref(false)
let timer: ReturnType<typeof setInterval> | null = null

const intentLabels: Record<string, string> = {
  screen: '智能筛选', stock_detail: '个股研究', compare: '多股对比',
  announcement: '公告检索', unsupported: '不支持请求',
}

async function loadList() {
  loadingList.value = true
  try {
    const r = await listRecentTasks(page.value, 20)
    tasks.value = r.items
    total.value = r.total
  } finally {
    loadingList.value = false
  }
}

async function loadDetail(id: string) {
  detailLoading.value = true
  try {
    const [t, tr] = await Promise.all([getAgentTask(id), getAgentTrace(id)])
    task.value = t
    steps.value = tr.steps
    if (t.status === 'running' || t.status === 'pending') {
      startPolling(id)
    }
  } finally {
    detailLoading.value = false
  }
}

function startPolling(id: string) {
  if (timer) clearInterval(timer)
  polling.value = true
  timer = setInterval(async () => {
    try {
      const t = await getAgentTask(id)
      task.value = t
      const tr = await getAgentTrace(id)
      steps.value = tr.steps
      if (t.status === 'succeeded' || t.status === 'failed') {
        clearInterval(timer!)
        timer = null
        polling.value = false
        loadList()
      }
    } catch {
      /* 忽略 */
    }
  }, 1200)
}

async function openTask(id: string) {
  router.push(`/trace/${id}`)
}

function onRowClick(row: unknown) {
  const id = (row as { id?: string })?.id
  if (id) void openTask(id)
}

onMounted(async () => {
  await loadList()
  if (taskId.value) {
    await loadDetail(taskId.value)
  }
})

watch(taskId, (id) => {
  if (timer) clearInterval(timer)
  timer = null
  if (id) loadDetail(id)
})

const statusMeta: Record<string, { type: 'success' | 'warning' | 'danger' | 'info'; label: string }> = {
  succeeded: { type: 'success', label: '成功' },
  running: { type: 'warning', label: '执行中' },
  pending: { type: 'info', label: '等待中' },
  failed: { type: 'danger', label: '失败' },
}

const isFunctionCalling = computed(() => {
  const r = task.value?.result as { tool_mode?: string } | null | undefined
  return r?.tool_mode === 'function_calling'
})
</script>

<template>
  <div class="page-container trace-page">
    <h2 class="page-title">Agent 执行轨迹</h2>
    <p class="muted">
      展示 LangGraph 工作流的每一步：节点、工具、输入输出摘要、耗时、重试与错误。不展示模型内部思维链。
    </p>

    <div class="layout">
      <div class="left">
        <div class="card">
          <h3 class="card-title">发起新任务</h3>
          <NaturalLanguageBox compact />
        </div>

        <div class="card">
          <h3 class="card-title">最近任务（{{ total }}）</h3>
          <el-table
            :data="tasks"
            v-loading="loadingList"
            @row-click="onRowClick"
            class="task-table"
          >
            <el-table-column prop="query" label="查询" min-width="200" show-overflow-tooltip>
              <template #default="{ row }">
                <span class="query-text">{{ row.query }}</span>
              </template>
            </el-table-column>
            <el-table-column label="意图" width="100">
              <template #default="{ row }">
                {{ intentLabels[row.intent] || row.intent }}
              </template>
            </el-table-column>
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag :type="statusMeta[row.status]?.type" size="small" effect="light">
                  <span class="dot" :class="`dot-${row.status === 'succeeded' ? 'ok' : row.status === 'running' ? 'run' : row.status === 'failed' ? 'fail' : 'idle'}`" />
                  {{ statusMeta[row.status]?.label || row.status }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="耗时" width="90">
              <template #default="{ row }">
                {{ row.duration_ms ?? '—' }} ms
              </template>
            </el-table-column>
          </el-table>
          <el-pagination
            v-model:current-page="page"
            :total="total"
            :page-size="20"
            layout="prev, pager, next"
            small
            class="pager"
            @current-change="loadList"
          />
        </div>
      </div>

      <div class="right">
        <el-empty v-if="!taskId" description="选择左侧任务查看执行详情" />
        <el-skeleton v-else-if="detailLoading && !task" :rows="10" animated />
        <template v-else-if="task">
          <div class="card">
            <div class="task-head">
              <div>
                <h3 class="card-title" style="margin-bottom: 6px">任务详情</h3>
                <p class="query-big">{{ task.query }}</p>
                <div class="task-meta muted">
                  意图：{{ intentLabels[task.intent] || task.intent }} ·
                  <el-tag
                    v-if="isFunctionCalling"
                    size="small"
                    type="success"
                    effect="light"
                  >Function-Calling 工具调度</el-tag>
                  <el-tag
                    v-else
                    size="small"
                    type="info"
                    effect="plain"
                  >确定性图调度</el-tag>
                  <DataSourceBadge :source="task.data_mode" />
                  <template v-if="task.duration_ms !== null && task.duration_ms !== undefined">
                    · 耗时 {{ task.duration_ms }} ms
                  </template>
                  <template v-if="task.created_at"> · {{ task.created_at }}</template>
                </div>
              </div>
              <el-tag :type="statusMeta[task.status]?.type" effect="dark" size="large">
                {{ statusMeta[task.status]?.label }}
              </el-tag>
            </div>
            <el-alert v-if="task.error" type="error" :closable="false" :title="task.error" class="task-error" />
            <div v-if="task.parsed_query" class="parsed-box">
              <div class="parsed-title muted">解析结果（结构化 JSON）</div>
              <pre class="parsed-json">{{ JSON.stringify(task.parsed_query, null, 2) }}</pre>
            </div>
          </div>

          <div class="card">
            <h3 class="card-title">
              执行步骤（{{ steps.length }}）
              <el-tag v-if="polling" size="small" type="warning" effect="light" round>实时刷新中…</el-tag>
            </h3>
            <TraceTimeline :steps="steps" />
          </div>

          <div class="card">
            <h3 class="card-title">研究报告</h3>
            <div v-if="task.report" class="report-box">
              <MarkdownView :content="task.report" />
            </div>
            <el-skeleton v-else-if="task.status === 'running' || task.status === 'pending'" :rows="6" animated />
            <el-empty v-else description="无报告" :image-size="60" />
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page-title {
  color: var(--fr-green-dark);
  margin: 0 0 4px;
}
.layout {
  display: grid;
  grid-template-columns: 1fr 1.4fr;
  gap: 16px;
  margin-top: 14px;
}
.left, .right {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}
.task-table {
  cursor: pointer;
}
.query-text {
  color: #334155;
}
.pager {
  margin-top: 10px;
  justify-content: center;
}
.task-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}
.query-big {
  font-size: 15px;
  font-weight: 600;
  color: var(--fr-text);
  margin: 0 0 6px;
}
.task-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.task-error {
  margin-top: 10px;
}
.parsed-box {
  margin-top: 12px;
  background: #f8f7f2;
  border: 1px dashed var(--fr-gray-light);
  border-radius: 6px;
  padding: 8px 12px;
}
.parsed-json {
  margin: 6px 0 0;
  font-size: 12px;
  max-height: 260px;
  overflow: auto;
  color: #475569;
  white-space: pre-wrap;
  word-break: break-all;
}
.report-box {
  background: #fcfbf7;
  border: 1px solid var(--fr-gray-light);
  border-radius: 8px;
  padding: 8px 18px;
  max-height: 640px;
  overflow: auto;
}
@media (max-width: 960px) {
  .layout { grid-template-columns: 1fr; }
}
</style>
