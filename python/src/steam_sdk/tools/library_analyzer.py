"""Steam library statistics and LLM profile prompt generator (migrated from steam-python-tools, MIT License).

Pure standard-library implementation (``requests`` fetching logic removed; pass game dicts directly).
"""

from __future__ import annotations

import statistics
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class LibraryReport:
    total_games: int
    total_hours: float
    avg_hours: float
    median_hours: float
    over_hours_threshold: float
    over_threshold_count: int
    never_played_count: int
    dust_threshold_hours: float
    dust_collectors_count: int
    dust_rate_percent: float
    top_games: list[dict]
    recent_games: list[dict]
    playtime_distribution: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _forever_minutes(game: dict) -> int:
    value = game.get("playtime_forever", game.get("playtimeForever", 0)) or 0
    return max(int(value), 0)


def _weeks_minutes(game: dict) -> int:
    value = game.get("playtime_2weeks", game.get("playtime2Weeks", 0)) or 0
    return max(int(value), 0)


def analyze_library(
    games: list[dict],
    recent_games: list[dict] | None = None,
    dust_threshold_hours: float = 10.0,
    over_hours_threshold: float = 100.0,
) -> LibraryReport:
    """Compute playtime statistics for a list of owned games (Steam raw dicts or SDK camelCase dicts)."""
    total_games = len(games)
    minutes_list = [_forever_minutes(g) for g in games]
    hours_list = [m / 60.0 for m in minutes_list]
    total_hours = round(sum(hours_list), 1)
    avg_hours = round(total_hours / total_games, 1) if total_games else 0.0
    median_hours = round(statistics.median(hours_list), 1) if total_games else 0.0

    never_played = sum(1 for m in minutes_list if m == 0)
    over_threshold = sum(1 for m in minutes_list if m >= over_hours_threshold * 60)
    dust_minutes_max = dust_threshold_hours * 60
    dust_count = sum(1 for m in minutes_list if 0 < m < dust_minutes_max)
    dust_rate = round(dust_count / total_games * 100, 1) if total_games else 0.0

    sorted_games = sorted(games, key=_forever_minutes, reverse=True)
    top_games = [
        {"appid": g.get("appid"), "name": g.get("name") or f"app/{g.get('appid')}", "hours": round(_forever_minutes(g) / 60, 1)}
        for g in sorted_games[:10]
    ]

    if recent_games is None:
        recent_source = [g for g in games if _weeks_minutes(g) > 0]
    else:
        recent_source = recent_games
    recent_sorted = sorted(recent_source, key=_weeks_minutes, reverse=True)
    recent = [
        {"appid": g.get("appid"), "name": g.get("name") or f"app/{g.get('appid')}", "hours": round(_weeks_minutes(g) / 60, 1)}
        for g in recent_sorted
    ]

    buckets = {"0小时": 0, "0-2小时": 0, "2-10小时": 0, "10-50小时": 0, "50-100小时": 0, "100小时以上": 0}
    for h in hours_list:
        if h <= 0:
            buckets["0小时"] += 1
        elif h < 2:
            buckets["0-2小时"] += 1
        elif h < 10:
            buckets["2-10小时"] += 1
        elif h < 50:
            buckets["10-50小时"] += 1
        elif h < 100:
            buckets["50-100小时"] += 1
        else:
            buckets["100小时以上"] += 1

    return LibraryReport(
        total_games=total_games,
        total_hours=total_hours,
        avg_hours=avg_hours,
        median_hours=median_hours,
        over_hours_threshold=over_hours_threshold,
        over_threshold_count=over_threshold,
        never_played_count=never_played,
        dust_threshold_hours=dust_threshold_hours,
        dust_collectors_count=dust_count,
        dust_rate_percent=dust_rate,
        top_games=top_games,
        recent_games=recent,
        playtime_distribution=buckets,
    )


def build_prompt(report: LibraryReport) -> str:
    recent_text = "、".join(f"{g['name']}（{g['hours']}h）" for g in report.recent_games[:10]) or "近两周暂无游玩记录"
    top_lines = "\n".join(f"{i}. {g['name']}: {g['hours']}小时" for i, g in enumerate(report.top_games, 1))
    buckets_text = "、".join(f"{k}: {v}款" for k, v in report.playtime_distribution.items())
    return f"""你是一位资深的 Steam 游戏库分析师，擅长以幽默犀利又不失温度的口吻，对玩家的 Steam 游戏库进行深度画像分析。文风轻松俏皮，评价一针见血但不过度刻薄。

## 玩家游戏库统计数据

### 基础统计
- 游戏总数：{report.total_games} 款
- 总游玩时长：{report.total_hours} 小时
- 平均每款时长：{report.avg_hours} 小时（中位数：{report.median_hours} 小时）

### 游玩习惯
- 超过 {report.over_hours_threshold:g} 小时的游戏：{report.over_threshold_count} 款
- 完全未游玩的游戏（0 小时）：{report.never_played_count} 款
- 轻度试水后搁置的游戏（0 < 时长 < {report.dust_threshold_hours:g} 小时）：{report.dust_collectors_count} 款，占比 {report.dust_rate_percent}%
- 时长分布：{buckets_text}
- 最近两周游玩：{recent_text}

### 游戏时长 Top {len(report.top_games)}
{top_lines or "暂无数据"}

## 输出要求

请按以下五个维度输出分析报告，每个维度用【】标注标题：

### 【库存概况】
结合中位数与平均时长的差异分析玩家库存结构，给出玩家类型定性。

### 【游玩习惯分析】
分析深度游玩（长时长游戏）与浅尝辄止（未游玩、低时长游戏）的比例及近期活跃度。

### 【游戏偏好画像】
根据 Top 游戏名单推断核心品类与偏好（如游戏库标签信息未提供，不要编造具体标签统计）。

### 【库存亮点与槽点】
给出有趣的亮点与善意的吐槽，可结合未游玩/低时长库存调侃，但保持友好。

### 【一句话总结】
用一句话概括，参考句式："这是一个把 XX 当主职、XX 当副业、XX 当精神寄托的……"

注意：引用数据必须来自上方统计与名单（如具体款数、小时数），不要编造未提供的消费金额或标签数据。
"""
