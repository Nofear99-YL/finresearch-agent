<script setup lang="ts">
import type { AnnouncementItem } from '@/types'
import DataSourceBadge from './DataSourceBadge.vue'

defineProps<{
  items: AnnouncementItem[]
  loading?: boolean
}>()

const typeMeta: Record<string, string> = {
  财报: 'info', 分红: 'success', 回购: 'success', 增持: 'success',
  减持: 'danger', 重大合同: 'warning', 高管变动: 'info', 新闻: 'primary', 其他: 'info',
}

function typeTag(t: string): string {
  return typeMeta[t] || 'info'
}
</script>

<template>
  <div class="ann-table">
    <el-table :data="items" v-loading="loading" stripe max-height="420">
      <el-table-column prop="announce_date" label="发布日期" width="110" sortable />
      <el-table-column label="类型" width="90">
        <template #default="{ row }">
          <el-tag size="small" :type="typeTag(row.event_type) as 'info'" effect="light">{{ row.event_type }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="title" label="标题" min-width="260" show-overflow-tooltip />
      <el-table-column prop="content_summary" label="摘要" min-width="220" show-overflow-tooltip>
        <template #default="{ row }">
          <span class="muted">{{ row.content_summary || '—' }}</span>
        </template>
      </el-table-column>
      <el-table-column label="来源" width="150">
        <template #default="{ row }">
          <DataSourceBadge :source="row.source" />
        </template>
      </el-table-column>
      <el-table-column label="链接" width="90">
        <template #default="{ row }">
          <el-link v-if="row.url" :href="row.url" target="_blank" type="primary">原文</el-link>
          <span v-else class="muted">—</span>
        </template>
      </el-table-column>
    </el-table>
    <p class="muted note">
      注：公告反映公司经营事件，不能仅凭时间接近就认定事件导致股价变化；股价受多重因素影响。
    </p>
  </div>
</template>

<style scoped>
.note {
  margin-top: 8px;
}
</style>
