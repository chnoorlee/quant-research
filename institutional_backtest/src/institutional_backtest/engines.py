from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import backtrader as bt
import numpy as np
import pandas as pd
import vectorbt as vbt

from .data import MarketData


@dataclass(frozen=True)
class EngineResult:
    name: str
    equity: pd.Series
    returns: pd.Series
    orders: pd.DataFrame
    diagnostics: dict[str, Any]


def _as_series(values: pd.Series | pd.DataFrame, name: str) -> pd.Series:
    if isinstance(values, pd.DataFrame):
        if values.shape[1] != 1:
            raise ValueError(f"expected one portfolio group, got shape={values.shape}")
        values = values.iloc[:, 0]
    return values.astype(float).rename(name)


def run_vectorbt(
    data: MarketData,
    execution_targets: pd.DataFrame,
    config: dict,
    total_cost_bps: float | None = None,
) -> EngineResult:
    execution = config["execution"]
    if total_cost_bps is None:
        commission = float(execution["commission_bps"]) * 1e-4
        slippage = float(execution["slippage_bps"]) * 1e-4
    else:
        commission = 0.0
        slippage = float(total_cost_bps) * 1e-4
    portfolio = vbt.Portfolio.from_orders(
        close=data.close,
        size=execution_targets,
        size_type="targetpercent",
        direction="both",
        price=data.open,
        fees=commission,
        slippage=slippage,
        init_cash=float(execution["initial_cash"]),
        cash_sharing=True,
        call_seq="auto",
        group_by=True,
        freq="1D",
    )
    equity = _as_series(portfolio.value(group_by=True), "vectorbt_equity")
    returns = equity.pct_change(fill_method=None).fillna(0.0).rename("vectorbt_return")
    orders = portfolio.orders.records_readable.copy()
    return EngineResult(
        name="vectorbt",
        equity=equity,
        returns=returns,
        orders=orders,
        diagnostics={
            "engine_version": vbt.__version__,
            "commission_bps": commission * 1e4,
            "slippage_bps": slippage * 1e4,
            "order_count": int(len(orders)),
        },
    )


class _AdjustedPandasData(bt.feeds.PandasData):
    params = (
        ("datetime", None),
        ("open", "open"),
        ("high", "high"),
        ("low", "low"),
        ("close", "close"),
        ("volume", "volume"),
        ("openinterest", -1),
    )


class _CrossSectionalTargetStrategy(bt.Strategy):
    params = (("execution_targets", None),)

    def __init__(self) -> None:
        self.equity_rows: list[tuple[pd.Timestamp, float]] = []
        self.order_rows: list[dict[str, Any]] = []
        self.rejected_orders = 0
        self._executed_dates: set[pd.Timestamp] = set()

    def next_open(self) -> None:
        date = pd.Timestamp(self.datas[0].datetime.date(0))
        targets: pd.DataFrame = self.p.execution_targets
        if date not in targets.index or date in self._executed_dates:
            return
        row = targets.loc[date]
        if row.isna().all():
            return
        self._executed_dates.add(date)
        # Reductions and shorts go first, releasing cash before long purchases.
        planned = []
        # Backtrader's broker value still marks positions at the previous close
        # inside next_open. Revalue every position at the observable open before
        # translating target weights into share counts.
        broker_value = float(self.broker.getcash())
        for feed in self.datas:
            price = float(feed.open[0])
            if np.isfinite(price) and price > 0.0:
                broker_value += float(self.getposition(feed).size) * price
        for feed in self.datas:
            if feed._name not in row.index or not np.isfinite(row[feed._name]):
                continue
            price = float(feed.open[0])
            if not np.isfinite(price) or price <= 0.0:
                continue
            current_size = float(self.getposition(feed).size)
            target_value = float(row[feed._name]) * broker_value
            # Size from the observable next-open price. order_target_percent sizes
            # from Backtrader's previous close even under cheat-on-open, which can
            # create artificial margin failures after an overnight gap.
            target_size = int(target_value / price)
            planned.append((target_size - current_size, feed, target_size))
        for _, feed, target_size in sorted(planned, key=lambda item: item[0]):
            self.order_target_size(data=feed, target=target_size)

    def next(self) -> None:
        date = pd.Timestamp(self.datas[0].datetime.date(0))
        self.equity_rows.append((date, float(self.broker.getvalue())))

    def notify_order(self, order: bt.Order) -> None:
        if order.status not in (
            order.Completed, order.Canceled, order.Margin, order.Rejected, order.Expired
        ):
            return
        if order.status != order.Completed:
            self.rejected_orders += 1
        executed_date = None
        if order.executed.dt:
            executed_date = bt.num2date(order.executed.dt).replace(tzinfo=None).isoformat()
        self.order_rows.append(
            {
                "symbol": order.data._name,
                "status": order.getstatusname(),
                "side": "buy" if order.isbuy() else "sell",
                "created_size": float(order.created.size),
                "executed_size": float(order.executed.size),
                "executed_price": float(order.executed.price),
                "commission": float(order.executed.comm),
                "executed_at": executed_date,
            }
        )


def run_backtrader(
    data: MarketData, execution_targets: pd.DataFrame, config: dict
) -> EngineResult:
    execution = config["execution"]
    cerebro = bt.Cerebro(stdstats=False, cheat_on_open=True)
    cerebro.broker.setcash(float(execution["initial_cash"]))
    cerebro.broker.set_coo(True)
    cerebro.broker.setcommission(
        commission=float(execution["commission_bps"]) * 1e-4,
        # Target weights already encode 1.0 gross exposure. Backtrader multiplies
        # target sizing by commission-info leverage, so leverage must stay at 1.
        leverage=1.0,
        stocklike=True,
        commtype=bt.CommInfoBase.COMM_PERC,
        percabs=True,
    )
    cerebro.broker.set_slippage_perc(
        perc=float(execution["slippage_bps"]) * 1e-4,
        slip_open=True,
        slip_limit=True,
        slip_match=True,
        slip_out=False,
    )
    for symbol in data.symbols:
        frame = pd.DataFrame(
            {
                "open": data.open[symbol],
                "high": data.high[symbol],
                "low": data.low[symbol],
                "close": data.close[symbol],
                "volume": data.volume[symbol],
            }
        )
        cerebro.adddata(_AdjustedPandasData(dataname=frame), name=symbol)
    cerebro.addstrategy(_CrossSectionalTargetStrategy, execution_targets=execution_targets)
    strategy = cerebro.run(runonce=True, preload=True)[0]
    equity = (
        pd.DataFrame(strategy.equity_rows, columns=["date", "equity"])
        .drop_duplicates("date", keep="last")
        .set_index("date")["equity"]
        .reindex(data.close.index)
        .ffill()
        .fillna(float(execution["initial_cash"]))
        .rename("backtrader_equity")
    )
    returns = equity.pct_change(fill_method=None).fillna(0.0).rename("backtrader_return")
    orders = pd.DataFrame(strategy.order_rows)
    return EngineResult(
        name="backtrader",
        equity=equity,
        returns=returns,
        orders=orders,
        diagnostics={
            "engine_version": bt.__version__,
            "commission_bps": float(execution["commission_bps"]),
            "slippage_bps": float(execution["slippage_bps"]),
            "order_count": int(len(orders)),
            "rejected_order_count": int(strategy.rejected_orders),
        },
    )
