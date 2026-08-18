/** 与后端 Schema 对齐的 TypeScript 类型定义 */

export type Market = 'SH' | 'SZ' | 'BJ'
export type Operator = 'gt' | 'gte' | 'lt' | 'lte' | 'eq' | 'neq' | 'between'
export type Intent = 'screen' | 'stock_detail' | 'compare' | 'announcement' | 'unsupported'

export interface StockInfo {
  code: string
  name: string
  industry: string
  market: Market
  list_date?: string | null
  status: string
  is_st: boolean
}

export interface PaginatedStocks {
  items: StockInfo[]
  total: number
  page: number
  page_size: number
}

export interface PricePoint {
  trade_date: string
  open?: number | null
  high?: number | null
  low?: number | null
  close?: number | null
  pre_close?: number | null
  change_pct?: number | null
  volume?: number | null
  amount?: number | null
  source: string
  fetched_at?: string | null
}

export interface FilterCondition {
  field: string
  operator: Operator
  value: number | [number, number]
}

export interface ScreenRequest {
  markets: Market[]
  industry?: string | null
  period_years: number
  filters: FilterCondition[]
  sort_by: string
  descending: boolean
  limit: number
}

export interface ScreenResultItem {
  code: string
  name: string
  industry: string
  market: string
  latest_period: string
  pe: number | null
  pb: number | null
  total_market_cap: number | null
  revenue: number | null
  revenue_growth: number | null
  net_profit: number | null
  net_profit_growth: number | null
  roe: number | null
  gross_margin: number | null
  net_margin: number | null
  debt_ratio: number | null
  operating_cash_flow: number | null
  free_cash_flow: number | null
  fundamental_score: number | null
  source: string
  data_date: string
}

export interface ScreenResponse {
  query: ScreenRequest
  total: number
  items: ScreenResultItem[]
  data_mode: string
  computed_at: string
  notes: string[]
}

export interface TrendPoint {
  period: string
  label: string
  revenue: number | null
  revenue_yoy: number | null
  net_profit: number | null
  net_profit_yoy: number | null
  roe: number | null
  gross_margin: number | null
  net_margin: number | null
  debt_ratio: number | null
  operating_cash_flow: number | null
  free_cash_flow: number | null
  eps: number | null
  source: string
}

export interface FinancialSummary {
  code: string
  name: string
  trends: TrendPoint[]
  latest_quarter?: TrendPoint | null
  latest_valuation: Record<string, number | null>
  data_mode: string
  data_date: string
  warning?: string | null
}

export interface AnnouncementItem {
  id?: number | null
  code: string
  title: string
  announce_date: string
  event_type: string
  source: string
  url?: string | null
  content_summary?: string | null
}

export interface CompareRequest {
  codes: string[]
  period_years: number
}

export interface CompareRow {
  code: string
  name: string
  industry: string
  market: string
  pe: number | null
  pb: number | null
  total_market_cap: number | null
  revenue_growth: number | null
  net_profit_growth: number | null
  roe: number | null
  gross_margin: number | null
  net_margin: number | null
  debt_ratio: number | null
  operating_cash_flow: number | null
  ocf_to_net_profit: number | null
  source: string
  data_date: string
}

export interface CompareDimension {
  dimension: string
  label: string
  unit: string
  metrics: Record<string, number | string | null>
}

export interface CompareResponse {
  request: CompareRequest
  rows: CompareRow[]
  dimensions: CompareDimension[]
  trends: Record<string, TrendPoint[]>
  data_mode: string
  notes: string[]
}

export interface ParsedQuery {
  intent: Intent
  query: string
  markets: Market[]
  industry?: string | null
  period_years: number
  codes: string[]
  names: string[]
  filters: FilterCondition[]
  sort_by: string
  descending: boolean
  announcement_keyword?: string | null
  announcement_event_type?: string | null
  unsupported_reason?: string | null
}

export interface AgentStepInfo {
  node_name: string
  status: 'pending' | 'running' | 'succeeded' | 'failed' | 'skipped'
  tool_name: string
  input_summary?: string | null
  output_summary?: string | null
  duration_ms?: number | null
  retried: number
  error?: string | null
  seq: number
  created_at?: string | null
}

export interface AgentTaskInfo {
  id: string
  query: string
  intent: string
  status: 'pending' | 'running' | 'succeeded' | 'failed'
  parsed_query?: ParsedQuery | null
  result?: Record<string, unknown> | null
  report?: string | null
  error?: string | null
  data_mode: string
  duration_ms?: number | null
  created_at?: string | null
  updated_at?: string | null
}

export interface AgentTraceResponse {
  task: AgentTaskInfo
  steps: AgentStepInfo[]
}

export interface HealthInfo {
  status: string
  app: string
  version: string
  data_mode: string
  llm_available: boolean
  llm_model?: string | null
  providers: string[]
  uptime_seconds: number
  time: string
}

export interface EvaluationSummary {
  total_cases: number
  executed_cases: number
  intent_accuracy: number
  condition_parse_accuracy: number
  tool_success_rate: number
  calculation_pass_rate: number
  full_task_success_rate: number
  avg_duration_ms: number
  failure_distribution: Record<string, number>
  category_counts: Record<string, number>
  data_mode: string
}

export interface EvaluationCaseView {
  id: number
  query: string
  category: string
  expected_intent: string
  notes?: string | null
  last_result?: {
    actual_intent?: string | null
    intent_correct?: boolean | null
    condition_parse_correct?: boolean | null
    tool_success?: boolean | null
    calculation_correct?: boolean | null
    full_success?: boolean | null
    duration_ms?: number | null
    failure_reason?: string | null
  } | null
}

export const FIELD_LABELS: Record<string, string> = {
  pe: 'PE(TTM)',
  pb: 'PB',
  total_market_cap: '总市值(亿元)',
  revenue: '营业收入(亿元)',
  revenue_growth: '营收增长率(%)',
  net_profit: '净利润(亿元)',
  net_profit_growth: '净利润增长率(%)',
  roe: 'ROE(%)',
  gross_margin: '毛利率(%)',
  net_margin: '净利率(%)',
  debt_ratio: '资产负债率(%)',
  operating_cash_flow: '经营现金流(亿元)',
  free_cash_flow: '自由现金流(亿元)',
  fundamental_score: '综合评分',
}
