"""steam_sdk — Steam 数据统一访问 SDK 的 Python 绑定（纯标准库零依赖）。"""

from .client import SteamClient, SteamSdkError
from .functions import (
    get_achievements,
    get_app_details,
    get_global_achievements,
    get_owned_games,
    get_player_count,
    get_price,
    get_price_history,
    get_steam_live_deals,
    get_steam_live_game,
    get_steam_live_home,
    get_steam_live_search,
    get_wishlist,
)

__version__ = "0.1.0"

__all__ = [
    "SteamClient",
    "SteamSdkError",
    "get_app_details",
    "get_price",
    "get_price_history",
    "get_player_count",
    "get_achievements",
    "get_global_achievements",
    "get_owned_games",
    "get_wishlist",
    "get_steam_live_deals",
    "get_steam_live_game",
    "get_steam_live_search",
    "get_steam_live_home",
]
