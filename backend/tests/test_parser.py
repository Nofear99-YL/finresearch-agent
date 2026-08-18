"""自然语言解析测试（规则通道，无 LLM Key 也可确定性验证）。"""
from __future__ import annotations

from app.services.parser import RuleParser, parse_query


UNIVERSE = [
    ("贵州茅台", "600519.SH", "白酒"),
    ("五粮液", "000858.SZ", "白酒"),
    ("泸州老窖", "000568.SZ", "白酒"),
    ("宁德时代", "300750.SZ", "电池"),
    ("比亚迪", "002594.SZ", "汽车"),
    ("招商银行", "600036.SH", "银行"),
]


def test_parse_code_identification():
    parsed = RuleParser().parse("帮我看看600519的基本面", UNIVERSE)
    assert parsed.intent == "stock_detail"
    assert parsed.codes == ["600519.SH"]


def test_parse_company_name_identification():
    parsed = RuleParser().parse("分析贵州茅台最近三年的基本面变化", UNIVERSE)
    assert parsed.intent == "stock_detail"
    assert "贵州茅台" in parsed.names


def test_parse_multi_condition_screen():
    parsed = RuleParser().parse(
        "筛选近三年营收持续增长、ROE高于15%、资产负债率低于50%的公司", UNIVERSE
    )
    assert parsed.intent == "screen"
    assert parsed.period_years == 3
    fields = {f.field for f in parsed.filters}
    assert fields == {"revenue_growth", "roe", "debt_ratio"}
    ops = {f.operator for f in parsed.filters}
    assert ops == {"gt", "lt"}
    by_field = {f.field: f for f in parsed.filters}
    assert by_field["roe"].value == 15          # 大小写不敏感 + 数值正确
    assert by_field["debt_ratio"].value == 50
    assert by_field["revenue_growth"].value == 0


def test_parse_between():
    parsed = RuleParser().parse("筛选ROE在10%到20%之间、资产负债率低于40%的公司", UNIVERSE)
    roe = [f for f in parsed.filters if f.field == "roe"][0]
    assert roe.operator == "between"
    assert roe.value == [10.0, 20.0]


def test_parse_industry():
    parsed = RuleParser().parse("筛选半导体行业的龙头企业", UNIVERSE)
    assert parsed.intent == "screen"
    assert parsed.industry == "半导体"


def test_parse_compare():
    parsed = RuleParser().parse("对比贵州茅台、五粮液和泸州老窖的盈利能力", UNIVERSE)
    assert parsed.intent == "compare"
    assert "贵州茅台" in parsed.names


def test_parse_announcement():
    parsed = RuleParser().parse("查询宁德时代近期的重要公告", UNIVERSE)
    assert parsed.intent == "announcement"
    assert "宁德时代" in parsed.names


def test_parse_unsupported():
    parsed = RuleParser().parse("预测贵州茅台明天的股价", UNIVERSE)
    assert parsed.intent == "unsupported"
    assert parsed.unsupported_reason


def test_parse_unsupported_buy():
    parsed = RuleParser().parse("帮我推荐几只可以买入的股票", UNIVERSE)
    assert parsed.intent == "unsupported"


def test_parse_empty_query():
    parsed = RuleParser().parse("", UNIVERSE)
    assert parsed.intent == "screen"


def test_parse_query_entrypoint_no_llm():
    # 无 Key 时应回退规则解析，不抛异常
    parsed = parse_query("筛选ROE高于15%的公司")
    assert parsed.intent == "screen"
    assert any(f.field == "roe" for f in parsed.filters)
