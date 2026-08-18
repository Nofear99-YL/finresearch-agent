import { defineStore } from 'pinia'
import { ref } from 'vue'
import { fetchHealth } from '@/api'
import type { HealthInfo } from '@/types'

export const useAppStore = defineStore('app', () => {
  const health = ref<HealthInfo | null>(null)
  const backendOnline = ref(false)
  const loaded = ref(false)

  async function loadHealth() {
    try {
      health.value = await fetchHealth()
      backendOnline.value = true
    } catch {
      backendOnline.value = false
    } finally {
      loaded.value = true
    }
  }

  const isMock = () => health.value?.data_mode === 'mock'

  return { health, backendOnline, loaded, loadHealth, isMock }
})
