import { healthHttp, http } from './client'
import type {
  AgentTaskInfo,
  AgentTraceResponse,
  AnnouncementItem,
  CompareRequest,
  CompareResponse,
  EvaluationCaseView,
  EvaluationSummary,
  FinancialSummary,
  HealthInfo,
  PaginatedStocks,
  ScreenRequest,
  ScreenResponse,
  StockInfo,
} from '@/types'

// ---------- 系统 ----------
export async function fetchHealth(): Promise<HealthInfo> {
  const { data } = await healthHttp.get<HealthInfo>('/health')
  return data
}

// ---------- 股票 ----------
export async function searchStocks(params: {
  keyword?: string
  industry?: string
  market?: string
  page?: number
  page_size?: number
}): Promise<PaginatedStocks> {
  const { data } = await http.get<PaginatedStocks>('/stocks/search', { params })
  return data
}

export async function screenStocks(req: ScreenRequest): Promise<ScreenResponse> {
  const { data } = await http.post<ScreenResponse>('/stocks/screen', req)
  return data
}

export async function getStock(code: string): Promise<{
  stock: StockInfo
  latest_price: { close: number; trade_date: string; change_pct: number; source: string } | null
  data_mode: string
}> {
  const { data } = await http.get(`/stocks/${encodeURIComponent(code)}`)
  return data
}

export async function getFinancials(code: string, years = 5): Promise<FinancialSummary> {
  const { data } = await http.get<FinancialSummary>(
    `/stocks/${encodeURIComponent(code)}/financials`,
    { params: { years } },
  )
  return data
}

export async function getAnnouncements(
  code: string,
  params?: { keyword?: string; event_type?: string; limit?: number },
): Promise<AnnouncementItem[]> {
  const { data } = await http.get<AnnouncementItem[]>(
    `/stocks/${encodeURIComponent(code)}/announcements`,
    { params },
  )
  return data
}

export async function compareStocks(req: CompareRequest): Promise<CompareResponse> {
  const { data } = await http.post<CompareResponse>('/stocks/compare', req)
  return data
}

// ---------- Agent ----------
export async function createAgentTask(query: string): Promise<AgentTaskInfo> {
  const { data } = await http.post<AgentTaskInfo>('/agent/tasks', { query })
  return data
}

export async function getAgentTask(taskId: string): Promise<AgentTaskInfo> {
  const { data } = await http.get<AgentTaskInfo>(`/agent/tasks/${taskId}`)
  return data
}

export async function getAgentTrace(taskId: string): Promise<AgentTraceResponse> {
  const { data } = await http.get<AgentTraceResponse>(`/agent/tasks/${taskId}/trace`)
  return data
}

export async function listRecentTasks(page = 1, page_size = 20): Promise<{ items: AgentTaskInfo[]; total: number }> {
  const { data } = await http.get('/agent/tasks', { params: { page, page_size } })
  return data
}

// ---------- 评测 ----------
export async function getEvaluationSummary(): Promise<EvaluationSummary> {
  const { data } = await http.get<EvaluationSummary>('/evaluations/summary')
  return data
}

export async function getEvaluationCases(): Promise<{ items: EvaluationCaseView[]; total: number }> {
  const { data } = await http.get('/evaluations/cases')
  return data
}

export async function runEvaluations(): Promise<EvaluationSummary> {
  const { data } = await http.post<EvaluationSummary>('/evaluations/run')
  return data
}
