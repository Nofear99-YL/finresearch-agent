<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { createAgentTask } from '@/api'

defineProps<{
  compact?: boolean
}>()

const router = useRouter()
const query = ref('')
const submitting = ref(false)

const examples = [
  '筛选近三年营收持续增长、ROE 高于 15%、资产负债率低于 50% 的公司',
  '找出估值较低、经营现金流连续为正的半导体企业',
  '分析贵州茅台最近三年的基本面变化',
  '对比贵州茅台、五粮液和泸州老窖的盈利能力',
  '查询宁德时代近期重要公告及其潜在影响',
]

async function submit(text?: string) {
  const q = (text ?? query.value).trim()
  if (!q) {
    ElMessage.warning('请输入研究需求')
    return
  }
  submitting.value = true
  try {
    const task = await createAgentTask(q)
    ElMessage.success('任务已创建，正在执行…')
    router.push(`/trace/${task.id}`)
  } finally {
    submitting.value = false
  }
}

function useExample(example: string) {
  query.value = example
  void submit(example)
}
</script>

<template>
  <div class="nl-box" :class="{ compact }">
    <el-input
      v-model="query"
      type="textarea"
      :rows="compact ? 2 : 4"
      placeholder="用自然语言描述研究需求，例如：筛选近三年营收持续增长、ROE 高于 15%、资产负债率低于 50% 的公司"
      maxlength="500"
      show-word-limit
    />
    <div class="actions">
      <el-button type="primary" :loading="submitting" @click="submit()">
        开始研究（Agent 工作流）
      </el-button>
      <span class="muted hint">由 LangGraph 驱动：解析意图 → 检索数据 → 确定性计算 → 生成报告</span>
    </div>
    <div class="examples">
      <span class="muted">示例：</span>
      <el-tag
        v-for="(ex, i) in examples"
        :key="i"
        class="example-tag"
        type="info"
        effect="plain"
        @click="useExample(ex)"
      >
        {{ ex }}
      </el-tag>
    </div>
  </div>
</template>

<style scoped>
.nl-box .actions {
  margin-top: 10px;
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.examples {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.example-tag {
  cursor: pointer;
}
.example-tag:hover {
  border-color: var(--fr-green);
  color: var(--fr-green);
}
</style>
