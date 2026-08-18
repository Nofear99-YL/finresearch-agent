<script setup lang="ts">
import * as echarts from 'echarts'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{
  indicators: { name: string; max: number }[]
  series: { name: string; value: number[] }[]
  height?: number
}>()

const el = ref<HTMLDivElement | null>(null)
let chart: echarts.ECharts | null = null

function render() {
  if (!el.value) return
  chart = chart || echarts.init(el.value)
  chart.setOption(
    {
      color: ['#1c5a45', '#b45309', '#2563eb', '#7c3aed', '#0e7490'],
      tooltip: {},
      legend: { top: 0, textStyle: { color: '#4b5563', fontSize: 12 } },
      radar: {
        indicator: props.indicators,
        radius: '62%',
        splitArea: { areaStyle: { color: ['#fbfaf6', '#f2f0e9'] } },
        axisName: { color: '#4b5563', fontSize: 12 },
        splitLine: { lineStyle: { color: '#d9d5c9' } },
      },
      series: [
        {
          type: 'radar',
          data: props.series.map((s) => ({ name: s.name, value: s.value })),
          symbolSize: 4,
          areaStyle: { opacity: 0.08 },
        },
      ],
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
watch(() => [props.indicators, props.series], render, { deep: true })
</script>

<template>
  <div ref="el" :style="{ height: `${props.height || 340}px`, width: '100%' }" />
</template>
