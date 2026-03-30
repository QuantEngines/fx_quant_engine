from __future__ import annotations

from datetime import datetime, time, timezone


def is_within_market_hours(
    now_utc: datetime,
    open_hhmm: str,
    close_hhmm: str,
) -> bool:
    open_h, open_m = [int(x) for x in open_hhmm.split(":")]
    close_h, close_m = [int(x) for x in close_hhmm.split(":")]
    open_t = time(hour=open_h, minute=open_m)
    close_t = time(hour=close_h, minute=close_m)
    t = now_utc.astimezone(timezone.utc).time()
    return open_t <= t <= close_t
