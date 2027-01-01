"""Module-level convenience functions delegating to :class:`steam_sdk.SteamClient`."""

from __future__ import annotations

from typing import Any

from .client import SteamClient


def _client(client: SteamClient | None, kwargs: dict[str, Any]) -> SteamClient:
    return client if client is not None else SteamClient(**kwargs)


def get_app_details(appid: int, *, client: SteamClient | None = None, **client_kwargs: Any) -> dict[str, Any]:
    return _client(client, client_kwargs).get_app_details(appid)


def get_price(appid: int, *, client: SteamClient | None = None, **client_kwargs: Any) -> dict[str, Any]:
    return _client(client, client_kwargs).get_price(appid)


def get_price_history(appid: int, *, client: SteamClient | None = None, **client_kwargs: Any) -> dict[str, Any]:
    return _client(client, client_kwargs).get_price_history(appid)


def get_player_count(appid: int, *, client: SteamClient | None = None, **client_kwargs: Any) -> dict[str, Any]:
    return _client(client, client_kwargs).get_player_count(appid)


def get_achievements(
    appid: int, steam_id: str | None = None, *, client: SteamClient | None = None, **client_kwargs: Any
) -> dict[str, Any]:
    return _client(client, client_kwargs).get_achievements(appid, steam_id)


def get_global_achievements(appid: int, *, client: SteamClient | None = None, **client_kwargs: Any) -> dict[str, Any]:
    return _client(client, client_kwargs).get_global_achievements(appid)


def get_owned_games(
    steam_id: str | None = None, *, client: SteamClient | None = None, **client_kwargs: Any
) -> dict[str, Any]:
    return _client(client, client_kwargs).get_owned_games(steam_id)


def get_wishlist(
    steam_id: str | None = None, *, client: SteamClient | None = None, **client_kwargs: Any
) -> dict[str, Any]:
    return _client(client, client_kwargs).get_wishlist(steam_id)


def get_steam_live_deals(*, client: SteamClient | None = None, **filters_and_kwargs: Any) -> dict[str, Any]:
    # Split explicit SteamClient constructor kwargs from deal query filters.
    ctor_keys = {
        "api_key",
        "steam_id",
        "cc",
        "lang",
        "steam_live_base_url",
        "timeout",
        "retries",
        "opener",
        "store_base_url",
        "web_api_base_url",
        "store_front_base",
    }
    client_kwargs = {k: v for k, v in filters_and_kwargs.items() if k in ctor_keys}
    filters = {k: v for k, v in filters_and_kwargs.items() if k not in ctor_keys}
    return _client(client, client_kwargs).get_steam_live_deals(**filters)


def get_steam_live_game(appid: int, *, client: SteamClient | None = None, **client_kwargs: Any) -> dict[str, Any]:
    return _client(client, client_kwargs).get_steam_live_game(appid)


def get_steam_live_search(
    query: str, *, client: SteamClient | None = None, **client_kwargs: Any
) -> dict[str, Any]:
    return _client(client, client_kwargs).get_steam_live_search(query)


def get_steam_live_home(
    region: str | None = None, *, client: SteamClient | None = None, **client_kwargs: Any
) -> Any:
    return _client(client, client_kwargs).get_steam_live_home(region)
