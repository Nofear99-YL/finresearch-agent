import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: () => import('@/views/HomeView.vue'), meta: { title: '智能检索' } },
    { path: '/screen', name: 'screen', component: () => import('@/views/ScreenResultView.vue'), meta: { title: '筛选结果' } },
    { path: '/stock/:code', name: 'stock', component: () => import('@/views/StockDetailView.vue'), meta: { title: '个股研究' } },
    { path: '/compare', name: 'compare', component: () => import('@/views/CompareView.vue'), meta: { title: '多股对比' } },
    { path: '/trace', name: 'trace', component: () => import('@/views/TraceView.vue'), meta: { title: 'Agent 轨迹' } },
    { path: '/trace/:taskId', name: 'trace-detail', component: () => import('@/views/TraceView.vue'), meta: { title: 'Agent 轨迹' } },
    { path: '/evaluation', name: 'evaluation', component: () => import('@/views/EvaluationView.vue'), meta: { title: '评测中心' } },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.afterEach((to) => {
  document.title = `${String(to.meta.title ?? '')} · FinResearch Agent`
})

export default router
