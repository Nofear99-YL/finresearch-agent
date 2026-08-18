<script setup lang="ts">
import * as echarts from 'echarts'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

export interface SeriesSpec {
  name: string
  type: 'line' | 'bar' | 'area'
  data: (number | null)[]
  color?: string
  yAxisIndex?: number
  unit?: string
}

const props = withDefaults(
  defineProps<{
    labels: string[]
    series: SeriesSpec[]
    height?: number
    yName?: string
    y2Name?: string
  }>(),
  { height: 300, yName: '', y2Name: '' },
)

const el = ref<HTMLDivElement | null>(null)
let chart: echarts.ECharts | null = null

function render() {
  if (!el.value) return
  chart = chart || echarts.init(el.value)
  const series = props.series.map((s) => ({
    name: s.name,
    type: s.type === 'area' ? 'line' : s.type,
    stack: undefined as string | undefined,
    smooth: true,
    showSymbol: false,
    data: s.data,
    yAxisIndex: s.yAxisIndex ?? 0,
    itemStyle: s.color ? { color: s.color } : undefined,
    lineStyle: s.color ? { color: s.color } : undefined,
    areaStyle: s.type === 'area' ? { opacity: 0.12 } : undefined,
    connectNulls: true,
  }))
  chart.setOption(
    {
      color: ['#1c5a45', '#b45309', '#2563eb', '#7c3aed', '#0e7490', '#be123c'],
      tooltip: {
        trigger: 'axis',
        valueFormatter: (v: unknown) => (v === null || v === undefined ? '—' : Number(v).toLocaleString('zh-CN', { maximumFractionDigits: 2 })),
      },
      legend: { top: 0, textStyle: { color: '#4b5563', fontSize: 12 } },
      grid: { left: 48, right: 48, top: 34, bottom: 30 },
      xAxis: {
        type: 'category',
        data: props.labels,
        axisLine: { lineStyle: { color: '#cbd5e1' } },
        axisLabel: { color: '#6b7280' },
      },
      yAxis: [
        { type: 'value', name: props.yName, nameTextStyle: { color: '#9ca3af' }, splitLine: { lineStyle: { color: '#eef1f4' } }, axisLabel: { color: '#6b7280' } },
        ...(props.y2Name
          ? [{ type: 'value', name: props.y2Name, nameTextStyle: { color: '#9ca3af' }, splitLine: { show: false }, axisLabel: { color: '#6b7280' } }]
          : []),
      ],
      series,
    },
    true,
  )
}

function resize() {
  chart?.resize()
}

onMounted(() => {
  render()
  window.addEventListener('resize', resize)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  chart?.dispose()
})
watch(() => [props.labels, props.series], render, { deep: true })
</script>

<template>
  <div ref="el" :style="{ height: `${height}px`, width: '100%' }" class="trend-chart" />
</template>
