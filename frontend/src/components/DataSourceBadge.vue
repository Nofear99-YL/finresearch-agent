<script setup lang="ts">
import { computed } from 'vue'
import { useAppStore } from '@/stores/app'

const props = defineProps<{
  source?: string | null
  dataDate?: string | null
  label?: string | null
}>()

const app = useAppStore()

const isMock = computed(() => {
  if (props.source) return props.source === 'mock'
  return app.health?.data_mode === 'mock'
})

const text = computed(() => {
  if (props.label) return props.label
  return isMock.value ? '演示数据' : props.source || '数据源'
})
</script>

<template>
  <span class="source-badge">
    <el-tag v-if="isMock" size="small" type="warning" effect="light" round>演示数据</el-tag>
    <el-tag v-else size="small" type="success" effect="plain" round>{{ text }}</el-tag>
    <span v-if="dataDate" class="date muted">数据日期 {{ dataDate }}</span>
  </span>
</template>

<style scoped>
.source-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  vertical-align: middle;
}
.date {
  font-size: 12px;
}
</style>
