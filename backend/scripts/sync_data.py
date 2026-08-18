"""数据同步脚本：将基础数据批量写入 SQLite。

用法（在 backend 目录，激活 .venv）：
    python scripts/sync_data.py --mock          # 写入 Mock 演示数据（无需 Token）
    python scripts/sync_data.py --top 50        # 用 Tushare 同步前 50 只股票（需 TUSHARE_TOKEN）
    python scripts/sync_data.py --all           # 同步全市场（谨慎，耗时较长）

说明：
- 不重复写入相同（股票、日期、报告期）的数据（唯一约束 + upsert）
- 行情为前复权口径；财务指标统一为年报 + 最新季报
- 数据保存 source / report_period / fetched_at
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def main() -> None:
    from app.core.config import get_settings
    from app.core.database import init_db
    from app.services.stock_data import StockDataService

    parser = argparse.ArgumentParser(description="FinResearch 数据同步")
    parser.add_argument("--mock", action="store_true", help="写入 Mock 演示数据")
    parser.add_argument("--top", type=int, default=None, help="同步前 N 只股票（真实源）")
    parser.add_argument("--all", action="store_true", help="同步全市场股票列表（仅列表，不拉全量行情）")
    args = parser.parse_args()

    settings = get_settings()
    init_db()
    service = StockDataService()

    if args.mock:
        logger.info("开始写入 Mock 演示数据...")
        service.seed_demo_data()
        logger.info("Mock 演示数据写入完成。")
        return

    if service.data_mode == "mock":
        logger.warning("未配置 TUSHARE_TOKEN，无法使用真实数据源。请使用 --mock 或配置环境变量。")
        return

    # 真实源同步
    logger.info("同步股票列表...")
    n = service.sync_stock_list()
    logger.info("同步 %d 只股票", n)

    from app.core.database import SessionLocal
    from app.models import Stock

    db = SessionLocal()
    try:
        top = args.top or settings.sync_top_n
        codes = [c for (c,) in db.query(Stock.code).limit(top).all()] if not args.all else [
            c for (c,) in db.query(Stock.code).all()
        ]
    finally:
        db.close()

    logger.info("同步 %d 只股票的行情与财务指标...", len(codes))
    for code in codes:
        try:
            prices = service.get_daily_prices(code)
            metrics = service.get_financial_metrics(code, years=5)
            logger.info("  %s: 行情 %d 条, 财务 %d 条", code, len(prices), len(metrics))
        except Exception as exc:
            logger.warning("  %s 同步失败: %s", code, exc)
    logger.info("同步完成。")


if __name__ == "__main__":
    main()
