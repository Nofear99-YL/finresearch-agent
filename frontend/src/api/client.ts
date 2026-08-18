import axios from 'axios'
import { ElMessage } from 'element-plus'

export const http = axios.create({
  baseURL: '/api/v1',
  timeout: 60000,
})

http.interceptors.response.use(
  (resp) => resp,
  (error) => {
    const detail = error?.response?.data?.detail
    const msg =
      typeof detail === 'string'
        ? detail
        : detail?.map?.((d: { msg: string }) => d.msg).join('；') ||
          error?.message ||
          '请求失败'
    ElMessage.error(msg)
    return Promise.reject(error)
  },
)

export const healthHttp = axios.create({ baseURL: '/', timeout: 10000 })
