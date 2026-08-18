<script setup lang="ts">
defineProps<{
  label: string
  value: string
  sub?: string
  tone?: 'normal' | 'good' | 'warn' | 'bad'
}>()
</script>

<template>
  <div class="metric-card" :class="`tone-${tone || 'normal'}`">
    <div class="metric-label">{{ label }}</div>
    <div class="metric-value">{{ value }}</div>
    <div v-if="sub" class="metric-sub muted">{{ sub }}</div>
  </div>
</template>

<style scoped>
.metric-card {
  border: 1px solid var(--fr-gray-light);
  border-radius: 8px;
  padding: 12px 14px;
  background: var(--fr-card);
  border-left: 3px solid var(--fr-gray-light);
}
.metric-label {
  color: var(--fr-gray);
  font-size: 12px;
  margin-bottom: 6px;
}
.metric-value {
  font-size: 19px;
  font-weight: 600;
  color: var(--fr-text);
  font-variant-numeric: tabular-nums;
}
.metric-sub {
  margin-top: 4px;
  font-size: 11px;
}
.tone-good { border-left-color: #2f855a; }
.tone-warn { border-left-color: #d97706; }
.tone-bad { border-left-color: var(--fr-danger); }
</style>
