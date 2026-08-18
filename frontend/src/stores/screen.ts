import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { ScreenRequest, ScreenResponse } from '@/types'

export const useScreenStore = defineStore('screen', () => {
  const lastRequest = ref<ScreenRequest | null>(null)
  const lastResponse = ref<ScreenResponse | null>(null)

  function setResult(req: ScreenRequest, resp: ScreenResponse) {
    lastRequest.value = req
    lastResponse.value = resp
  }

  return { lastRequest, lastResponse, setResult }
})
