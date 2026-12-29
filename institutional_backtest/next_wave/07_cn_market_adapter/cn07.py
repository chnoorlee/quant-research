"""Single-security, opening auction diagnostic. No network or order routing."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal as D, ROUND_HALF_UP
import re


def money(x):
    return x.quantize(D(".01"), rounding=ROUND_HALF_UP)


def amount(x):
    v = D(str(x))
    if not v.is_finite() or v < 0:
        raise ValueError("invalid amount")
    return v


def day(x):
    d = date.fromisoformat(x)
    if d.isoformat() != x or d.weekday() >= 5:
        raise ValueError("expected local session date")
    return x


@dataclass(frozen=True)
class Session:
    date: str
    raw_open: str | None
    listed: bool | None
    halted: bool | None
    action_clear: bool | None
    band: str                 # bounded / exempt / unknown
    lower: str | None = None
    upper: str | None = None

    def veto(self, buy):
        if self.listed is False:
            return "inactive"
        if self.halted is True:
            return "halt"
        if self.listed is not True or self.halted is not False or self.action_clear is not True:
            return "unknown_status_or_action"
        if self.raw_open is None:
            return "missing_open"
        p = amount(self.raw_open)
        if not p or p != money(p):
            return "invalid_open"
        if self.band == "exempt" and self.lower is self.upper is None:
            return None
        if self.band != "bounded" or None in (self.lower, self.upper):
            return "unknown_limit"
        lo, hi = amount(self.lower), amount(self.upper)
        if not (0 < lo < hi and lo <= p <= hi and money(lo) == lo and money(hi) == hi):
            return "inconsistent_limit"
        if (buy and p == hi) or (not buy and p == lo):
            return "limit"
        return None


def costs(value, buy, rates, slip_bp):
    commission, minimum, transfer, stamp = map(amount, rates)
    return sum(money(v) for v in (
        max(minimum, value * commission),
        value * transfer,
        D(0) if buy else value * stamp,
        value * amount(slip_bp) / 10000,
    ))


def replay(symbol, calendar, sessions, orders, fees, cash="1000000", slip_bp=0):
    """orders: [close date, signed integer shares], input order breaks ties."""
    if not re.fullmatch(r"[0-9]{6}\.(XSHG|XSHE|XBSE)", symbol):
        raise ValueError("symbol")
    days = [day(x) for x in calendar]
    if not days or sorted(set(days)) != days:
        raise ValueError("calendar must increase")
    bars = [Session(**x) for x in sessions]
    by_date = {s.date: s for s in bars}
    if len(by_date) != len(bars) or by_date.keys() - set(days):
        raise ValueError("duplicate or off-calendar row")
    queue = {d: [] for d in days}
    for t, n in orders:
        if t not in days[:-1] or type(n) is not int or not n or n % 100:
            raise ValueError("need next session and signed 100-share lots")
        queue[days[days.index(t)+1]].append(n)
    for k in fees:
        if date.fromisoformat(k).isoformat() != k:
            raise ValueError("fee date")
    cash = amount(cash)
    shares = 0
    log = []
    frozen = False
    for t in days[1:]:
        s = by_date.get(t)
        if shares and (not s or s.listed is not True or s.action_clear is not True):
            frozen = True  # a missing entitlement/delisting cannot be silently skipped
        available = shares
        for n in queue[t]:
            buy = n > 0
            reason = "unresolved_inventory" if frozen else (
                s.veto(buy) if s else "missing_session")
            key = max((k for k in fees if k <= t), default=None)
            if not reason and not key:
                reason = "unknown_fee"
            if not reason and -n > available:
                reason = "no_short" if -n > shares else "T+1"
            fee = D(0)
            if not reason:
                gross = amount(s.raw_open) * n
                charge = costs(abs(gross), buy, fees[key], slip_bp)
                if gross + charge > cash:
                    reason = "cash"
                else:
                    cash -= gross + charge
                    shares += n
                    available += min(n, 0)
                    fee = charge
            log.append(dict(date=t, requested=n, status=reason or "fill",
                            cost=str(fee), cash=str(cash), shares=shares))
    return dict(symbol=symbol, research_only=True, pit=False, frozen=frozen,
                shares=shares, cash=str(cash), events=log)
