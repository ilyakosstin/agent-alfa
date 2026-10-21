"""Дневной бюджет на LLM (SPEC §10.2): сумма cost_rub из llm_calls за текущие сутки по МСК."""
from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

from ..settings import LlmCfg


class BudgetExhausted(Exception):
    pass


def day_start(tz_name: str, now: datetime | None = None) -> datetime:
    tz = ZoneInfo(tz_name)
    now = (now or datetime.now(tz)).astimezone(tz)
    return datetime.combine(now.date(), time.min, tzinfo=tz)


def cost_rub(cfg: LlmCfg, role: str, tokens_in: int, tokens_out: int) -> float:
    price = cfg.prices_rub_per_1k.get(role)
    if price is None:
        return 0.0
    return tokens_in / 1000 * price.input + tokens_out / 1000 * price.output


class Budget:
    def __init__(self, cfg: LlmCfg, conn=None):
        self.cfg = cfg
        self.conn = conn

    def spent_today(self) -> float:
        if self.conn is None:
            return 0.0
        row = self.conn.execute("SELECT coalesce(sum(cost_rub), 0) AS s FROM llm_calls WHERE ts >= %s",
                                (day_start(self.cfg.budget_timezone),)).fetchone()
        return float(row["s"])

    def remaining(self) -> float:
        return self.cfg.daily_budget_rub - self.spent_today()

    def exhausted(self) -> bool:
        return self.remaining() <= 0

    def check(self) -> None:
        if self.exhausted():
            raise BudgetExhausted(f"daily budget {self.cfg.daily_budget_rub} RUB exhausted")
