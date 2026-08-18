<script setup lang="ts">
import type { AgentStepInfo } from '@/types'

defineProps<{
  steps: AgentStepInfo[]
}>()

const statusMeta: Record<string, { cls: string; label: string; dot: string }> = {
  running: { cls: 'is-running', label: '执行中', dot: 'dot-run' },
  succeeded: { cls: '', label: '成功', dot: 'dot-ok' },
  failed: { cls: 'is-failed', label: '失败', dot: 'dot-fail' },
  pending: { cls: '', label: '等待中', dot: 'dot-idle' },
  skipped: { cls: '', label: '跳过', dot: 'dot-idle' },
}

const nodeLabels: Record<string, string> = {
  intent_parser: '意图解析',
  planner: '研究计划',
  tool_router: '工具路由(Function-Calling)',
  stock_search: '股票搜索',
  fundamental_fetcher: '财务数据获取',
  screener: '确定性筛选',
  announcement_search: '公告检索',
  data_validator: '数据校验',
  report_generator: '报告生成',
  fallback_handler: '失败兜底',
}

function nodeLabel(name: string) {
  return nodeLabels[name] || name
}
</script>

<template>
  <el-timeline class="trace-timeline">
    <el-timeline-item
      v-for="(step, i) in steps"
      :key="i"
      :timestamp="step.created_at || ''"
      :type="step.status === 'failed' ? 'danger' : step.status === 'running' ? 'warning' : 'success'"
      placement="top"
    >
      <div class="step-card" :class="statusMeta[step.status]?.cls">
        <div class="step-head">
          <span class="dot" :class="statusMeta[step.status]?.dot || 'dot-idle'" />
          <strong>{{ nodeLabel(step.node_name) }}</strong>
          <el-tag size="small" effect="plain" class="step-status">
            {{ statusMeta[step.status]?.label || step.status }}
          </el-tag>
          <el-tag v-if="step.retried" size="small" type="warning" effect="light" round>已重试 {{ step.retried }} 次</el-tag>
          <span class="step-tool muted" v-if="step.tool_name">工具：{{ step.tool_name }}</span>
          <span class="step-duration muted" v-if="step.duration_ms !== null && step.duration_ms !== undefined">
            {{ step.duration_ms }} ms
          </span>
        </div>
        <div v-if="step.input_summary" class="step-io">
          <span class="io-key">输入</span>{{ step.input_summary }}
        </div>
        <div v-if="step.output_summary" class="step-io">
          <span class="io-key">输出</span>{{ step.output_summary }}
        </div>
        <el-alert
          v-if="step.error"
          type="error"
          :closable="false"
          show-icon
          :title="step.error"
          class="step-error"
        />
      </div>
    </el-timeline-item>
  </el-timeline>
</template>

<style scoped>
.trace-timeline {
  padding-left: 4px;
}
.step-card {
  border: 1px solid var(--fr-gray-light);
  border-radius: 8px;
  padding: 10px 14px;
  background: #fcfbf7;
}
.step-card.is-failed {
  border-color: #f3b7b2;
  background: #fdf3f2;
}
.step-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.step-tool {
  margin-left: 4px;
}
.step-duration {
  margin-left: auto;
}
.step-io {
  margin-top: 6px;
  font-size: 12.5px;
  color: #475569;
  background: #fff;
  border: 1px dashed var(--fr-gray-light);
  border-radius: 4px;
  padding: 6px 8px;
  word-break: break-all;
}
.io-key {
  display: inline-block;
  background: var(--fr-green-light);
  color: var(--fr-green-dark);
  border-radius: 3px;
  font-size: 11px;
  padding: 0 5px;
  margin-right: 6px;
}
.step-error {
  margin-top: 8px;
}
</style>
