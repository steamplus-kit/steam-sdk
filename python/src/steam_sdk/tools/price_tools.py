"""Pure price and discount analysis helpers (migrated from steam-python-tools, MIT License).

Rewritten to use only Python's standard library (no ``requests`` dependency).
"""

from __future__ import annotations

import csv
from datetime import date, datetime
from pathlib import Path
from typing import Any


def format_price(price_obj: dict[str, Any] | None) -> str:
    """Format a ``{"amount": ..., "currency": ...}`` mapping as a human-readable string."""
    if not isinstance(price_obj, dict):
        return "N/A"
    amount = price_obj.get("amount")
    if amount is None:
        return "N/A"
    currency = str(price_obj.get("currency", "")).upper()
    symbols = {"CNY": "¥", "USD": "$", "EUR": "€"}
    symbol = symbols.get(currency)
    return f"{symbol}{float(amount):.2f}" if symbol else f"{float(amount):.2f} {currency}".strip()


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")[:10]).date()
    except ValueError:
        return None


def first_discount_days(history: list[dict], release_date: str | None) -> dict[int, int]:
    """Return ``{discount_cut_percent: days_after_release}`` for the first occurrence of each cut."""
    released = parse_date(release_date)
    if released is None:
        return {}

    ordered = sorted(history, key=lambda item: str(item.get("timestamp") or ""))
    result: dict[int, int] = {}
    for item in ordered:
        deal = item.get("deal") or {}
        cut = deal.get("cut") or 0
        day = parse_date(item.get("timestamp"))
        if cut and cut > 0 and cut not in result and day is not None:
            result[int(cut)] = (day - released).days
    return result


def analyze_price_history(history: list[dict]) -> dict[str, Any]:
    """Summarize a list of ITAD-style history entries using pure stdlib math.

    Each entry may have ``{"timestamp": ..., "deal": {"cut": int, "price": {"amount": float}}}``.
    Returns ``{"count", "min_price", "max_cut", "avg_cut", "best_timestamp"}``.
    """
    prices: list[float] = []
    cuts: list[float] = []
    best_price: float | None = None
    best_timestamp: str | None = None
    max_cut = 0
    for item in history:
        deal = (item or {}).get("deal") or {}
        cut = deal.get("cut") or 0
        cuts.append(float(cut))
        if int(cut) > max_cut:
            max_cut = int(cut)
        amount = (deal.get("price") or {}).get("amount")
        if isinstance(amount, (int, float)):
            prices.append(float(amount))
            if best_price is None or amount < best_price:
                best_price = float(amount)
                best_timestamp = item.get("timestamp")
    return {
        "count": len(history),
        "min_price": min(prices) if prices else None,
        "max_cut": max_cut,
        "avg_cut": round(sum(cuts) / len(cuts), 2) if cuts else 0.0,
        "best_timestamp": best_timestamp,
    }


def read_appids_from_csv(csv_path: Path) -> list[str]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            return []
        id_column = next((col for col in reader.fieldnames if col.lower() == "steam_id"), None)
        if id_column is None:
            raise ValueError(f"{csv_path}: CSV 中缺少 steam_id 列")
        values = [(row.get(id_column) or "").strip() for row in reader]
    return [v for v in values if v]


def collect_appids(raw_values: list[str], csv_files: list[str] | None = None) -> list[str]:
    """Normalize comma-separated AppIDs / ``app/<id>`` strings and optional CSV files into a unique list."""
    collected: list[str] = []
    for raw in raw_values:
        collected.extend(part.strip() for part in str(raw).replace("，", ",").split(",") if part.strip())
    for csv_file in csv_files or []:
        collected.extend(read_appids_from_csv(Path(csv_file).expanduser()))

    unique: list[str] = []
    seen: set[str] = set()
    for value in collected:
        digits = value.removeprefix("app/")
        if not digits.isdigit() or int(digits) <= 0:
            raise ValueError(f"无效的 Steam AppID: {value!r}")
        normalized = str(int(digits))
        if normalized not in seen:
            seen.add(normalized)
            unique.append(normalized)
    return unique
