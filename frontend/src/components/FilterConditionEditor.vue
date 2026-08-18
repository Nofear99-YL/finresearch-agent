<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { screenStocks } from '@/api'
import { useScreenStore } from '@/stores/screen'
import { FIELD_LABELS } from '@/types'
import type { FilterCondition, Market, Operator, ScreenRequest } from '@/types'

const router = useRouter()
const store = useScreenStore()
const submitting = ref(false)

const markets: { label: string; value: Market }[] = [
  { label: '沪市', value: 'SH' },
  { label: '深市', value: 'SZ' },
  { label: '北交所', value: 'BJ' },
]

const fieldOptions = Object.entries(FIELD_LABELS).map(([value, label]) => ({ value, label }))
const operatorLabels: Record<Operator, string> = {
  gt: '大于', gte: '大于等于', lt: '小于', lte: '小于等于', eq: '等于', neq: '不等于', between: '区间',
}

const req = reactive<ScreenRequest>({
  markets: ['SH', 'SZ', 'BJ'],
  industry: '',
  period_years: 3,
  filters: [],
  sort_by: 'fundamental_score',
  descending: true,
  limit: 50,
})

function addFilter() {
  req.filters.push({ field: 'roe', operator: 'gte', value: 15 })
}

function removeFilter(i: number) {
  req.filters.splice(i, 1)
}

function onFilterValueChange(f: FilterCondition) {
  // between 需要数组
  if (f.operator === 'between' && !Array.isArray(f.value)) {
    f.value = [0, 100]
  }
}

async function run() {
  if (req.filters.length === 0) {
    ElMessage.warning('请至少添加一个筛选条件')
    return
  }
  submitting.value = true
  try {
    const resp = await screenStocks({ ...req, industry: req.industry || null })
    store.setResult({ ...req, industry: req.industry || null }, resp)
    ElMessage.success(`筛选完成，命中 ${resp.total} 只`)
    router.push('/screen')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="filter-editor">
    <div class="row">
      <div class="field">
        <span class="label">市场</span>
        <el-checkbox-group v-model="req.markets" size="small">
          <el-checkbox-button v-for="m in markets" :key="m.value" :value="m.value">
            {{ m.label }}
          </el-checkbox-button>
        </el-checkbox-group>
      </div>
      <div class="field">
        <span class="label">行业</span>
        <el-input v-model="req.industry" placeholder="如：半导体 / 白酒" clearable style="width: 160px" />
      </div>
      <div class="field">
        <span class="label">周期</span>
        <el-select v-model="req.period_years" style="width: 110px" size="small">
          <el-option v-for="n in [1, 2, 3, 4, 5]" :key="n" :label="`近 ${n} 年`" :value="n" />
        </el-select>
      </div>
    </div>

    <div v-for="(f, i) in req.filters" :key="i" class="condition-row">
      <el-select v-model="f.field" style="width: 170px" size="small">
        <el-option v-for="opt in fieldOptions" :key="opt.value" :label="opt.label" :value="opt.value" />
      </el-select>
      <el-select v-model="f.operator" style="width: 130px" size="small" @change="onFilterValueChange(f)">
        <el-option v-for="(label, op) in operatorLabels" :key="op" :label="label" :value="op" />
      </el-select>
      <template v-if="f.operator === 'between'">
        <el-input-number v-model="(f.value as [number, number])[0]" size="small" :controls="false" style="width: 130px" />
        <span class="muted">—</span>
        <el-input-number v-model="(f.value as [number, number])[1]" size="small" :controls="false" style="width: 130px" />
      </template>
      <el-input-number
        v-else
        v-model="f.value as number"
        size="small"
        :controls="false"
        style="width: 150px"
      />
      <el-button size="small" text type="danger" @click="removeFilter(i)">删除</el-button>
    </div>

    <div class="row actions-row">
      <el-button size="small" @click="addFilter">+ 添加指标条件</el-button>
      <el-select v-model="req.sort_by" size="small" style="width: 170px">
        <el-option v-for="opt in fieldOptions" :key="opt.value" :label="`按 ${opt.label} 排序`" :value="opt.value" />
      </el-select>
      <el-select v-model="req.descending" size="small" style="width: 120px">
        <el-option :value="true" label="降序" />
        <el-option :value="false" label="升序" />
      </el-select>
      <el-select v-model="req.limit" size="small" style="width: 120px">
        <el-option v-for="n in [20, 50, 100]" :key="n" :label="`最多 ${n} 只`" :value="n" />
      </el-select>
      <el-button type="primary" :loading="submitting" @click="run">执行确定性筛选</el-button>
    </div>
    <p class="muted">
      条件由确定性程序计算（Pandas），模型不参与任何指标计算；空值股票不参与对应条件筛选。
    </p>
  </div>
</template>

<style scoped>
.filter-editor {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.row {
  display: flex;
  align-items: center;
  gap: 18px;
  flex-wrap: wrap;
}
.field {
  display: flex;
  align-items: center;
  gap: 8px;
}
.label {
  color: var(--fr-gray);
  font-size: 13px;
  white-space: nowrap;
}
.condition-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  background: #f8f7f2;
  border-radius: 6px;
  padding: 8px 10px;
}
.actions-row {
  justify-content: flex-start;
}
</style>
