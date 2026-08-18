<script setup lang="ts">
import { useAppStore } from '@/stores/app'

const app = useAppStore()
</script>

<template>
  <footer class="footer">
    <div class="footer-inner">
      <p class="disclaimer">
        ⚠️ 本系统仅用于研究与演示，<strong>不构成任何投资建议</strong>；不提供股价预测、不执行自动交易。
        <template v-if="app.health?.data_mode === 'mock'">
          当前为<el-tag size="small" type="warning" effect="light">演示数据</el-tag>模式（Mock），所有数据均为确定性生成的示例，不反映真实市场。
        </template>
        <template v-else-if="app.health?.data_mode === 'mixed'">
          数据来源：真实数据源 + 演示数据兜底，请以官方披露为准。
        </template>
      </p>
      <p class="copyright">FinResearch Agent · 应届生求职演示项目 · FastAPI + LangGraph + Vue3</p>
    </div>
  </footer>
</template>

<style scoped>
.footer {
  border-top: 1px solid var(--fr-gray-light);
  background: #fbfaf6;
  padding: 18px 16px 26px;
}
.footer-inner {
  max-width: 1200px;
  margin: 0 auto;
  text-align: center;
}
.disclaimer {
  color: #92400e;
  font-size: 12.5px;
  margin: 0 0 6px;
}
.copyright {
  color: var(--fr-gray);
  font-size: 12px;
  margin: 0;
}
</style>
