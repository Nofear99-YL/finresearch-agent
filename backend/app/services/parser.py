"""自然语言 → 结构化查询 解析器。

双通道设计：
1. LLM 通道：模型输出 JSON → Pydantic(ParsedQuery) 严格校验；
2. 规则通道：关键词/正则确定性解析，无 Key 或模型输出非法时兜底。

模型只负责理解意图与生成条件，所有计算与筛选由确定性程序完成。
"""
from __future__ import annotations

import logging
import re

from app.core.config import get_settings
from app.schemas.parse import ParsedQuery
from app.schemas.stock import normalize_code
from app.services.llm import get_llm_client

logger = logging.getLogger(__name__)

# ---------- 规则词表 ----------
FIELD_KEYWORDS: list[tuple[str, list[str]]] = [
    ("revenue_growth", ["营收增长", "收入增长", "营收复合", "收入复合", "营收增速", "收入增速"]),
    ("net_profit_growth", ["净利润增长", "利润增长", "净利增长", "净利润增速"]),
    ("roe", ["roe", "净资产收益率"]),
    ("gross_margin", ["毛利率"]),
    ("net_margin", ["净利率"]),
    ("debt_ratio", ["资产负债率", "负债率", "负债水平"]),
    ("pe", ["市盈率", "pe", "估值水平"]),
    ("pb", ["市净率", "pb"]),
    ("total_market_cap", ["市值"]),
    ("revenue", ["营收", "收入", "营业收入"]),
    ("net_profit", ["净利润", "净利"]),
    ("operating_cash_flow", ["经营现金流", "经营现金", "经营净现金流"]),
    ("free_cash_flow", ["自由现金流"]),
]

OP_PATTERNS: list[tuple[str, str]] = [
    # (operator, regex)
    ("between", r"(\d+(?:\.\d+)?)\s*(?:到|至|~|—|-)\s*(\d+(?:\.\d+)?)"),
    ("lt", r"(?:低于|小于|不超过|不高于|以下|少于)\s*(\d+(?:\.\d+)?)"),
    ("gt", r"(?:高于|大于|超过|以上|不少于|多于|至少)\s*(\d+(?:\.\d+)?)"),
]

# 关键字 -> operator
KEYWORD_RULES: list[tuple[str, str]] = [
    ("高于", "gt"), ("大于", "gt"), ("超过", "gt"), ("以上", "gte"),
    ("不低于", "gte"), ("至少", "gte"), ("低于", "lt"), ("小于", "lt"),
    ("不超过", "lte"), ("不高于", "lte"), ("以下", "lte"),
]

MARKET_KEYWORDS: list[tuple[str, str]] = [
    ("北交所", "BJ"), ("沪市", "SH"), ("上海", "SH"), ("上证", "SH"),
    ("深市", "SZ"), ("深圳", "SZ"), ("创业板", "SZ"),
]

INDUSTRY_KEYWORDS: list[str] = [
    "半导体", "白酒", "医药", "银行", "保险", "证券", "家电", "光伏", "电池", "汽车",
    "房地产", "软件", "化工", "有色金属", "食品饮料", "消费电子", "电力", "石油",
    "工程机械", "安防", "医疗器械", "中药", "面板", "自动化", "零售",
]

UNSUPPORTED_KEYWORDS: list[str] = [
    "预测", "涨到", "跌到", "目标价", "买入", "卖出", "抄底", "逃顶", "加仓", "减仓",
    "涨停", "跌停", "涨停预测", "明天涨", "下周涨", "推荐买", "能买", "能不能买", "该不该买",
    "量化交易", "自动交易", "打板",
]

# 条件类短语（出现即视为「筛选条件」，用于区分个股研究 vs 筛选意图）
FILTER_PHRASES: list[str] = [
    "高于", "低于", "大于", "小于", "以上", "以下", "不超过", "不低于",
    "至少", "超过", "为正", "为负", "持续增长", "连续为正",
]

CODE_PATTERN = re.compile(r"(\d{6})(?:\.(SH|SZ|BJ))?", re.IGNORECASE)


class RuleParser:
    """确定性规则解析器，任何输入都不抛异常。"""

    def parse(self, query: str, universe: list[tuple[str, str, str]] | None = None) -> ParsedQuery:
        q = (query or "").strip()
        if not q:
            return ParsedQuery(query=q, intent="screen")

        # 1) 不支持请求（预测/交易）优先拦截
        for kw in UNSUPPORTED_KEYWORDS:
            if kw in q:
                return ParsedQuery(
                    query=q, intent="unsupported",
                    unsupported_reason=f"请求包含预测/交易类关键词「{kw}」，本系统不提供股价预测与买卖建议。",
                )

        # 2) 代码与名称识别
        codes = self._extract_codes(q)
        names, name_codes = self._extract_names(q, universe)

        # 3) 公告/新闻检索意图
        if ("公告" in q or "新闻" in q or "事件" in q or "披露" in q) and len(codes) + len(name_codes) >= 1:
            return ParsedQuery(
                query=q,
                intent="announcement",
                codes=codes,
                names=names,
                announcement_keyword=self._extract_announcement_keyword(q),
                announcement_event_type=self._extract_event_type(q),
            )

        # 4) 对比意图
        if any(k in q for k in ["对比", "比较", "哪家", "谁更强", "谁更", "vs", " VS "]):
            return ParsedQuery(
                query=q, intent="compare", codes=codes, names=names,
                period_years=self._extract_years(q),
            )

        # 5) 个股研究意图（点名公司且无明显筛选条件）
        has_filters = self._looks_like_filter(q)
        if (len(codes) + len(name_codes)) == 1 and not has_filters and not self._has_market_word(q):
            return ParsedQuery(query=q, intent="stock_detail", codes=codes, names=names)

        # 6) 默认：筛选
        filters = self._extract_filters(q)
        markets = self._extract_markets(q)
        industry = self._extract_industry(q)
        period_years = self._extract_years(q)
        sort_by, descending = self._extract_sort(q)
        return ParsedQuery(
            query=q, intent="screen", codes=codes, names=names,
            markets=markets, industry=industry, period_years=period_years,
            filters=filters, sort_by=sort_by, descending=descending,
        )

    @staticmethod
    def _looks_like_filter(q: str) -> bool:
        """判断是否含筛选条件：百分号数值、条件短语、数值区间。"""
        if re.search(r"\d+(?:\.\d+)?\s*%", q):
            return True
        for phrase in FILTER_PHRASES:
            if phrase in q:
                return True
        if re.search(r"\d+(?:\.\d+)?\s*(?:到|至|~)\s*\d", q):
            return True
        return False

    # ---------- 子解析 ----------
    @staticmethod
    def _extract_codes(q: str) -> list[str]:
        codes: list[str] = []
        for m in CODE_PATTERN.finditer(q):
            raw = m.group(0)
            try:
                codes.append(normalize_code(raw))
            except ValueError:
                continue
        # 去重保序
        return list(dict.fromkeys(codes))[:5]

    @staticmethod
    def _extract_names(q: str, universe: list[tuple[str, str, str]] | None) -> tuple[list[str], list[str]]:
        if not universe:
            return [], []
        # 按名称长度降序匹配，取最长的包含关系
        matched: list[tuple[str, str]] = []  # (name, code)
        for name, code, _ in sorted(universe, key=lambda x: len(x[0]), reverse=True):
            if name and name in q and not any(name in m[0] for m in matched):
                matched.append((name, code))
        names = [m[0] for m in matched[:5]]
        codes = [m[1] for m in matched[:5]]
        return names, codes

    @staticmethod
    def _extract_years(q: str) -> int:
        m = re.search(r"(?:近|最近|过去|前)\s*(\d+)\s*年", q)
        if m:
            return max(1, min(5, int(m.group(1))))
        m = re.search(r"(\d+)\s*年(?:数据|财务|经营)?", q)
        if m:
            return max(1, min(5, int(m.group(1))))
        return 3

    def _extract_filters(self, q: str) -> list:
        filters: list = []
        q_lower = q.lower()
        seen_idx: set[int] = set()
        for field, kws in FIELD_KEYWORDS:
            for kw in kws:
                idx = q_lower.find(kw)
                if idx < 0 or idx in seen_idx:
                    continue
                # 营收/收入/净利润 的「增长」语境判断
                if field in ("revenue", "net_profit"):
                    after_kw = q[idx + len(kw):]
                    growth_marker = re.search(r"(增长|增速|复合|持续)", after_kw)
                    if growth_marker:
                        growth_field = "revenue_growth" if field == "revenue" else "net_profit_growth"
                        cond = self._growth_value(after_kw)
                        if cond:
                            filters.append({"field": growth_field, "operator": cond[0], "value": cond[1]})
                            seen_idx.add(idx)
                            break
                seen_idx.add(idx)
                operator, value = self._value_around(q, kw, idx)
                if value is None:
                    continue
                if operator == "between":
                    filters.append({"field": field, "operator": "between", "value": [value[0], value[1]]})
                else:
                    filters.append({"field": field, "operator": operator, "value": value})
                break
        return filters

    @staticmethod
    def _growth_value(after_kw: str) -> tuple[str, float] | None:
        """增长语境：优先取关键词后的明确数值；「持续/连续」或无数值 → 默认 > 0。"""
        head = after_kw[:14]
        if "持续" in head or "连续" in head:
            return "gt", 0.0
        m = re.search(r"(\d+(?:\.\d+)?)", head)
        if not m:
            return "gt", 0.0
        num = float(m.group(1))
        prefix = head[: m.start()]
        if any(w in prefix for w in ("超过", "高于", "大于", "以上", "至少")):
            return "gt", num
        if any(w in prefix for w in ("低于", "小于", "不超过", "以内")):
            return "lt", num
        return "gte", num

    @staticmethod
    def _value_around(q: str, kw: str, idx: int) -> tuple[str, float | list | None]:
        """在关键词之后找数值与运算符（限定近距离，避免串读其他条件的数值）。"""
        after = q[idx + len(kw):]
        head = after[:16]
        # 隐含条件：为正 / 为负
        if "为正" in head or "为正数" in head:
            return "gt", 0.0
        if "为负" in head:
            return "lt", 0.0
        # between: X到Y / X-Y（允许 % 号）
        m = re.search(r"(\d+(?:\.\d+)?)\s*%?\s*(?:到|至|~|—|-)\s*(\d+(?:\.\d+)?)\s*%?", head)
        if m:
            return "between", [float(m.group(1)), float(m.group(2))]
        m = re.search(r"(\d+(?:\.\d+)?)", head)
        if not m:
            return "gte", None
        num = float(m.group(1))
        prefix = head[: m.start()]
        if any(w in prefix for w in ("不高于", "不超过", "以内")):
            return "lte", num
        if any(w in prefix for w in ("低于", "小于", "以下")):
            return "lt", num
        if any(w in prefix for w in ("不低于", "至少")):
            return "gte", num
        if any(w in prefix for w in ("高于", "大于", "超过", "以上")):
            return "gt", num
        return "gte", num

    @staticmethod
    def _extract_markets(q: str) -> list[str]:
        markets: list[str] = []
        for kw, mkt in MARKET_KEYWORDS:
            if kw in q and mkt not in markets:
                markets.append(mkt)
        return markets or ["SH", "SZ", "BJ"]

    @staticmethod
    def _has_market_word(q: str) -> bool:
        return any(kw in q for kw, _ in MARKET_KEYWORDS)

    def _extract_industry(self, q: str) -> str | None:
        # 优先 "XX行业/XX股/XX企业/XX公司" 模式
        for ind in INDUSTRY_KEYWORDS:
            if ind in q:
                return ind
        return None

    def _extract_sort(self, q: str) -> tuple[str, bool]:
        if "估值" in q or "市盈率" in q:
            return "pe", False
        if "市值" in q and ("小" in q or "低" in q):
            return "total_market_cap", False
        if "成长" in q or "增长" in q:
            return "revenue_growth", True
        if "盈利" in q or "roe" in q.lower():
            return "roe", True
        if "负债" in q:
            return "debt_ratio", True
        return "fundamental_score", True

    @staticmethod
    def _extract_announcement_keyword(q: str) -> str | None:
        for kw in ["财报", "分红", "回购", "减持", "增持", "重大合同", "中标", "重组", "停牌"]:
            if kw in q:
                return kw
        return None

    @staticmethod
    def _extract_event_type(q: str) -> str | None:
        for kw, etype in [("分红", "分红"), ("回购", "回购"), ("减持", "减持"),
                          ("增持", "增持"), ("合同", "重大合同"), ("财报", "财报")]:
            if kw in q:
                return etype
        return None


class QueryParser:
    """统一解析入口：LLM 优先，规则兜底。"""

    def __init__(self) -> None:
        self.llm = get_llm_client()
        self.rules = RuleParser()

    def parse(self, query: str, universe: list[tuple[str, str, str]] | None = None) -> ParsedQuery:
        parsed = self._parse_with_llm(query)
        if parsed is not None:
            return parsed
        return self.rules.parse(query, universe)

    def _parse_with_llm(self, query: str) -> ParsedQuery | None:
        if not self.llm.available:
            return None
        system = (
            "你是一个 A 股基本面研究查询解析器。把用户的自然语言需求转换为严格的 JSON，"
            "字段必须符合给定结构。规则：\n"
            "1. 金额单位统一为亿元，比率统一为百分数（15% 写 15）；\n"
            "2. 股票代码统一为 600519.SH / 000001.SZ / 830799.BJ 格式；\n"
            "3. 增长率字段为 revenue_growth / net_profit_growth；\n"
            "4. intent 只能是 screen / stock_detail / compare / announcement / unsupported；\n"
            "5. 涉及预测涨跌、买卖建议、自动交易的请求 intent=unsupported 并写明 unsupported_reason；\n"
            "6. 你只输出 JSON，不要输出其他文字。"
        )
        try:
            parsed = self.llm.chat_json(system, query, ParsedQuery)
            if parsed is None:
                return None
            # 代码归一化二次校验
            norm: list[str] = []
            for c in parsed.codes:
                try:
                    norm.append(normalize_code(c))
                except ValueError:
                    return None
            parsed.codes = norm
            return parsed
        except Exception as exc:  # 任何异常回退规则
            logger.warning("LLM 解析失败，回退规则: %s", exc)
            return None


def get_universe_from_db(service) -> list[tuple[str, str, str]]:
    """从已同步股票表取 (name, code, industry)，用于名称识别；无数据返回空。"""
    try:
        stocks = service.search_stocks()
        return [(s.name, s.code, s.industry) for s in stocks]
    except Exception:
        return []


def parse_query(query: str, service=None) -> ParsedQuery:
    """便捷函数。service 用于提供名称 universe（可选）。"""
    universe = get_universe_from_db(service) if service is not None else None
    return QueryParser().parse(query, universe)


_parser: QueryParser | None = None


def get_query_parser() -> QueryParser:
    global _parser
    if _parser is None:
        _parser = QueryParser()
    return _parser
