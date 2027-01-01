"""Pure-stdlib Steam data client for Steam Web API, Steam Store API, and SteamLive."""

from __future__ import annotations

import json
import os
import socket
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener

USER_AGENT = "steam-sdk/0.1 (+https://github.com/steamplus-kit/steam-sdk)"
DEFAULT_STEAMLIVE_BASE_URL = "https://hub.leansoftx.com/steamlive"
MAX_RETRY_AFTER_SECONDS = 3.0


class SteamSdkError(Exception):
    """Unified SDK exception with a machine-readable ``code`` and optional HTTP ``status``."""

    def __init__(self, code: str, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status

    def __str__(self) -> str:
        if self.status is not None:
            return f"[{self.code}] (HTTP {self.status}) {self.message}"
        return f"[{self.code}] {self.message}"


def _validate_appid(appid: Any) -> int:
    if isinstance(appid, bool):
        raise SteamSdkError("INVALID_INPUT", f"Invalid Steam appid: {appid!r}")
    if isinstance(appid, str) and appid.strip().isdigit():
        appid = int(appid.strip())
    if not isinstance(appid, int) or appid <= 0:
        raise SteamSdkError("INVALID_INPUT", f"Invalid Steam appid: {appid!r} (expected positive integer)")
    return appid


def _retry_after_seconds(headers: Any) -> float | None:
    if headers is None:
        return None
    value = headers.get("Retry-After") or headers.get("retry-after")
    if value is None:
        return None
    try:
        return min(max(0.0, float(value)), MAX_RETRY_AFTER_SECONDS)
    except (TypeError, ValueError):
        return None


class SteamClient:
    """Unified Steam SDK client using only Python's standard library ``urllib``.

    ``opener`` may be an ``OpenerDirector``-like object with ``.open(request, timeout=...)``
    or a callable ``(request, timeout) -> response`` for test injection.
    """

    def __init__(
        self,
        api_key: str | None = None,
        steam_id: str | None = None,
        cc: str = "cn",
        lang: str = "schinese",
        steam_live_base_url: str | None = None,
        timeout: float = 10.0,
        retries: int = 2,
        opener: Any = None,
        store_base_url: str = "https://store.steampowered.com/api",
        web_api_base_url: str = "https://api.steampowered.com",
        store_front_base: str = "https://store.steampowered.com",
    ) -> None:
        self.api_key = api_key if api_key is not None else os.environ.get("STEAM_API_KEY")
        self.steam_id = steam_id or os.environ.get("STEAM_USER_ID") or os.environ.get("STEAM_ID")
        self.cc = cc or "cn"
        self.lang = lang or "schinese"
        base = steam_live_base_url or os.environ.get("STEAMLIVE_BASE_URL") or DEFAULT_STEAMLIVE_BASE_URL
        self.steam_live_base_url = base.rstrip("/")
        self.timeout = timeout
        self.retries = max(0, int(retries))
        self._opener = opener
        self.store_base_url = store_base_url.rstrip("/")
        self.web_api_base_url = web_api_base_url.rstrip("/")
        self.store_front_base = store_front_base.rstrip("/")

    def _open(self, req: Request) -> Any:
        if self._opener is None:
            return build_opener().open(req, timeout=self.timeout)
        if hasattr(self._opener, "open"):
            return self._opener.open(req, timeout=self.timeout)
        if callable(self._opener):
            try:
                return self._opener(req, timeout=self.timeout)
            except TypeError:
                return self._opener(req)
        raise SteamSdkError("UPSTREAM_ERROR", "Invalid opener/transport passed to SteamClient")

    def _get_json(self, url: str) -> Any:
        last_error: SteamSdkError | None = None
        for attempt in range(self.retries + 1):
            req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            try:
                resp = self._open(req)
            except HTTPError as exc:
                exc.read()
                exc.close()
                retryable = exc.code == 429 or exc.code >= 500
                if exc.code == 404:
                    raise SteamSdkError("NOT_FOUND", f"Resource not found (HTTP 404): {url}", status=404) from exc
                if retryable and attempt < self.retries:
                    wait = _retry_after_seconds(exc.headers)
                    time.sleep(wait if wait is not None else min(MAX_RETRY_AFTER_SECONDS, 0.25 * 2**attempt))
                    last_error = SteamSdkError("HTTP_ERROR", f"HTTP {exc.code} for {url}", status=exc.code)
                    continue
                raise SteamSdkError("HTTP_ERROR", f"HTTP {exc.code} for {url}", status=exc.code) from exc
            except TimeoutError as exc:
                if attempt < self.retries:
                    time.sleep(min(MAX_RETRY_AFTER_SECONDS, 0.25 * 2**attempt))
                    continue
                raise SteamSdkError("TIMEOUT", f"Request timed out after {self.timeout}s: {url}") from exc
            except URLError as exc:
                reason = getattr(exc, "reason", None)
                if isinstance(reason, (socket.timeout, TimeoutError)):
                    code = "TIMEOUT"
                    msg = f"Request timed out after {self.timeout}s: {url}"
                else:
                    code = "UPSTREAM_ERROR"
                    msg = f"Network request failed for {url}: {exc}"
                if attempt < self.retries:
                    time.sleep(min(MAX_RETRY_AFTER_SECONDS, 0.25 * 2**attempt))
                    continue
                raise SteamSdkError(code, msg) from exc
            except socket.timeout as exc:
                if attempt < self.retries:
                    time.sleep(min(MAX_RETRY_AFTER_SECONDS, 0.25 * 2**attempt))
                    continue
                raise SteamSdkError("TIMEOUT", f"Request timed out after {self.timeout}s: {url}") from exc
            except SteamSdkError:
                raise
            except Exception as exc:
                # Custom mock openers may raise arbitrary network-like errors
                err = exc
                if getattr(err, "code", None) in ("HTTP_ERROR", "TIMEOUT"):
                    raise
                if isinstance(err, TimeoutError):
                    raise SteamSdkError("TIMEOUT", f"Request timed out for {url}") from err
                raise SteamSdkError("UPSTREAM_ERROR", f"Network request failed for {url}: {err}") from err

            try:
                status = getattr(resp, "status", None)
                if status is None and hasattr(resp, "getcode"):
                    status = resp.getcode()
                headers = getattr(resp, "headers", None)
                if status is not None and (status == 404 or not (200 <= int(status) < 300)):
                    if (status == 429 or status >= 500) and attempt < self.retries:
                        time.sleep(_retry_after_seconds(headers) or min(MAX_RETRY_AFTER_SECONDS, 0.25 * 2**attempt))
                        continue
                    code = "NOT_FOUND" if status == 404 else "HTTP_ERROR"
                    raise SteamSdkError(code, f"HTTP {status} for {url}", status=int(status))
                if isinstance(resp, (dict, list)):
                    return resp
                raw = resp.read() if hasattr(resp, "read") else resp
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8")
                if isinstance(raw, str):
                    return json.loads(raw)
                return raw
            except SteamSdkError:
                raise
            except ValueError as exc:
                raise SteamSdkError("UPSTREAM_ERROR", f"Invalid JSON response from {url}: {exc}") from exc

        if last_error is not None:
            raise last_error
        raise SteamSdkError("UPSTREAM_ERROR", f"Request failed after retries: {url}")

    def _store_entry(self, appid: int) -> tuple[bool, dict[str, Any] | None]:
        url = f"{self.store_base_url}/appdetails?appids={appid}&cc={quote(self.cc)}&l={quote(self.lang)}"
        payload = self._get_json(url)
        entry = payload.get(str(appid)) if isinstance(payload, dict) else None
        if not isinstance(entry, dict):
            return False, None
        return bool(entry.get("success")), entry.get("data") if isinstance(entry.get("data"), dict) else None

    def get_app_details(self, appid: int) -> dict[str, Any]:
        aid = _validate_appid(appid)
        ok, data = self._store_entry(aid)
        if not ok or data is None:
            raise SteamSdkError("NOT_FOUND", f"Steam app not found: {aid}", status=404)
        platforms = []
        p = data.get("platforms") or {}
        for name in ("windows", "mac", "linux"):
            if p.get(name):
                platforms.append(name)
        release = data.get("release_date") or {}
        return {
            "appid": aid,
            "name": data.get("name") or "",
            "isFree": bool(data.get("is_free")),
            "type": data.get("type") or "game",
            "headerImage": data.get("header_image") or "",
            "shortDescription": data.get("short_description") or "",
            "developers": list(data.get("developers") or []),
            "publishers": list(data.get("publishers") or []),
            "releaseDate": release.get("date") if isinstance(release, dict) else None,
            "platforms": platforms,
            "source": "steam",
        }

    def get_price(self, appid: int) -> dict[str, Any]:
        aid = _validate_appid(appid)
        ok, data = self._store_entry(aid)
        if not ok or data is None:
            try:
                live = self.get_steam_live_game(aid)
                final = 0.0 if live["isFree"] else (live["priceCny"] if live["priceCny"] is not None else live["priceLocal"])
                initial = 0.0 if live["isFree"] else (live["originalCny"] if live["originalCny"] is not None else live["originalLocal"])
                final = 0 if final is None else final
                initial = final if initial is None else initial
                return {
                    "appid": aid,
                    "cc": self.cc,
                    "currency": "CNY",
                    "initial": initial,
                    "final": final,
                    "discountPercent": 0 if live["isFree"] else (live["discount"] or 0),
                    "isFree": bool(live["isFree"]),
                    "formattedFinal": f"¥{final:.2f}",
                    "formattedInitial": f"¥{initial:.2f}",
                    "source": "steamlive",
                }
            except SteamSdkError as exc:
                raise SteamSdkError("NOT_FOUND", f"Steam app not found: {aid}", status=404) from exc
        po = data.get("price_overview")
        if data.get("is_free") or not po:
            return {
                "appid": aid,
                "cc": self.cc,
                "currency": (po or {}).get("currency") or "CNY",
                "initial": 0,
                "final": 0,
                "discountPercent": 0,
                "isFree": True,
                "formattedFinal": (po or {}).get("final_formatted") or "Free",
                "formattedInitial": (po or {}).get("initial_formatted") or "",
                "source": "steam",
            }
        return {
            "appid": aid,
            "cc": self.cc,
            "currency": po.get("currency") or "CNY",
            "initial": po["initial"] / 100 if isinstance(po.get("initial"), (int, float)) else None,
            "final": po["final"] / 100 if isinstance(po.get("final"), (int, float)) else None,
            "discountPercent": po.get("discount_percent") or 0,
            "isFree": False,
            "formattedFinal": po.get("final_formatted") or "",
            "formattedInitial": po.get("initial_formatted") or "",
            "source": "steam",
        }

    def get_price_history(self, appid: int) -> dict[str, Any]:
        aid = _validate_appid(appid)
        data = self._get_json(f"{self.steam_live_base_url}/api/game/{aid}")
        if not data or data.get("error") or data.get("appid") is None:
            raise SteamSdkError("NOT_FOUND", f"SteamLive game not found: {aid}", status=404)
        current = data.get("priceCny") if data.get("priceCny") is not None else data.get("priceLocal")
        low = data.get("low") or {}
        lowest = data.get("lowestCny") if data.get("lowestCny") is not None else low.get("cny")
        original = data.get("originalCny") if data.get("originalCny") is not None else data.get("originalLocal")
        return {
            "appid": aid,
            "currency": "CNY",
            "currentPrice": current,
            "originalPrice": original,
            "discountPercent": data.get("discount") or 0,
            "lowestPrice": lowest,
            "lowestRegion": data.get("lowestRegion") or low.get("region"),
            "lowestAt": low.get("at"),
            "isHistoricalLow": lowest is not None and current is not None and current <= lowest,
            "prices": data.get("prices") or [],
            "source": "steamlive",
        }

    def get_player_count(self, appid: int) -> dict[str, Any]:
        aid = _validate_appid(appid)
        data = self._get_json(f"{self.web_api_base_url}/ISteamUserStats/GetNumberOfCurrentPlayers/v1/?appid={aid}")
        count = (data.get("response") or {}).get("player_count") if isinstance(data, dict) else None
        if not isinstance(count, (int, float)):
            raise SteamSdkError("UPSTREAM_ERROR", f"Steam did not return player_count for appid {aid}")
        from datetime import datetime, timezone

        return {"appid": aid, "playerCount": int(count), "fetchedAt": datetime.now(timezone.utc).isoformat()}

    def _global_achievements_list(self, aid: int) -> list[dict[str, Any]]:
        data = self._get_json(f"{self.web_api_base_url}/ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2/?gameid={aid}")
        items = (data.get("achievementpercentages") or {}).get("achievements") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise SteamSdkError("UPSTREAM_ERROR", f"Steam returned no global achievement data for appid {aid}")
        return [{"name": a.get("name", ""), "percent": float(a.get("percent", 0))} for a in items]

    def get_achievements(self, appid: int, steam_id: str | None = None) -> dict[str, Any]:
        aid = _validate_appid(appid)
        sid = steam_id or self.steam_id
        if self.api_key and sid and str(sid).strip():
            sid_str = str(sid).strip()
            url = self.web_api_base_url + "/ISteamUserStats/GetPlayerAchievements/v1/?" + urlencode(
                {"appid": aid, "steamid": sid_str, "key": self.api_key, "l": self.lang}
            )
            try:
                data = self._get_json(url)
                stats = (data or {}).get("playerstats") or {}
                raw_items = stats.get("achievements")
                if stats.get("success") is not False and isinstance(raw_items, list):
                    achievements = [
                        {
                            "name": a.get("apiname") or a.get("name") or "",
                            "displayName": a.get("name") or a.get("apiname") or "",
                            "achieved": a.get("achieved") == 1,
                            "unlockTime": a.get("unlocktime") or None,
                            "description": a.get("description") or "",
                        }
                        for a in raw_items
                    ]
                    total = len(achievements)
                    unlocked = sum(1 for a in achievements if a["achieved"])
                    percentage = round(unlocked / total * 100, 2) if total else 0.0
                    return {
                        "appid": aid,
                        "steamId": sid_str,
                        "mode": "player",
                        "total": total,
                        "unlocked": unlocked,
                        "percentage": percentage,
                        "achievements": achievements,
                    }
            except SteamSdkError:
                pass  # fall back to global achievement percentages

        achievements = self._global_achievements_list(aid)
        return {
            "appid": aid,
            "steamId": str(sid) if sid else None,
            "mode": "global",
            "total": len(achievements),
            "unlocked": 0,
            "percentage": 0,
            "achievements": achievements,
        }

    def get_global_achievements(self, appid: int) -> dict[str, Any]:
        aid = _validate_appid(appid)
        return {"appid": aid, "achievements": self._global_achievements_list(aid)}

    def get_owned_games(self, steam_id: str | None = None) -> dict[str, Any]:
        if not self.api_key:
            raise SteamSdkError("MISSING_API_KEY", "get_owned_games requires a Steam Web API key (api_key or STEAM_API_KEY)")
        sid = steam_id or self.steam_id
        if not sid or not str(sid).strip():
            raise SteamSdkError("INVALID_INPUT", "get_owned_games requires a steam_id (steam_id, STEAM_USER_ID or STEAM_ID)")
        sid_str = str(sid).strip()
        url = self.web_api_base_url + "/IPlayerService/GetOwnedGames/v0001/?" + urlencode(
            {
                "key": self.api_key,
                "steamid": sid_str,
                "include_appinfo": 1,
                "include_played_free_games": 1,
                "format": "json",
            }
        )
        data = self._get_json(url)
        raw_games = (data.get("response") or {}).get("games") if isinstance(data, dict) else None
        if not isinstance(raw_games, list):
            raise SteamSdkError("UPSTREAM_ERROR", f"Unable to retrieve owned games for {sid_str}; check profile privacy settings")
        games = [
            {
                "appid": g.get("appid"),
                "name": g.get("name") or "",
                "playtimeForever": g.get("playtime_forever") or 0,
                "playtime2Weeks": g.get("playtime_2weeks") or 0,
                "imgIconUrl": g.get("img_icon_url") or "",
            }
            for g in raw_games
        ]
        count = (data.get("response") or {}).get("game_count", len(games))
        return {"steamId": sid_str, "gameCount": count, "games": games}

    @staticmethod
    def _normalize_wishlist(payload: Any) -> list[dict[str, Any]] | None:
        if isinstance(payload, list):
            return [
                {"appid": int(it["appid"]), "priority": it.get("priority") or 0, "dateAdded": it.get("date_added") or it.get("dateAdded") or 0}
                for it in payload
                if isinstance(it, dict) and it.get("appid") is not None
            ]
        if isinstance(payload, dict):
            if isinstance(payload.get("items"), list):
                return SteamClient._normalize_wishlist(payload["items"])
            result = []
            for key, value in payload.items():
                if str(key).isdigit() and isinstance(value, dict):
                    result.append(
                        {
                            "appid": int(value.get("appid") or key),
                            "priority": value.get("priority") or 0,
                            "dateAdded": value.get("date_added") or value.get("dateAdded") or 0,
                        }
                    )
            return result
        return None

    def get_wishlist(self, steam_id: str | None = None) -> dict[str, Any]:
        sid = steam_id or self.steam_id
        if not sid or not str(sid).strip():
            raise SteamSdkError("INVALID_INPUT", "get_wishlist requires a steam_id (steam_id, STEAM_USER_ID or STEAM_ID)")
        sid_str = str(sid).strip()

        if self.api_key:
            url = self.web_api_base_url + "/IPlayerService/GetWishlist/v1/?" + urlencode(
                {"key": self.api_key, "steamid": sid_str, "format": "json"}
            )
            try:
                data = self._get_json(url)
                resp = data.get("response") if isinstance(data, dict) else None
                items = self._normalize_wishlist((resp or {}).get("items") if isinstance(resp, dict) else None)
                if items is not None:
                    return {"steamId": sid_str, "items": items}
            except SteamSdkError:
                pass

        public_url = f"{self.store_front_base}/wishlist/profiles/{quote(sid_str)}/wishlistdata/"
        try:
            payload = self._get_json(public_url)
            items = self._normalize_wishlist(payload)
            if items is not None:
                return {"steamId": sid_str, "items": items}
        except SteamSdkError as exc:
            raise SteamSdkError(
                exc.code if exc.code in ("TIMEOUT", "UPSTREAM_ERROR") else "UPSTREAM_ERROR",
                f"Unable to fetch wishlist for {sid_str} ({exc}). Ensure the profile wishlist is public or provide a valid api_key.",
            ) from exc
        raise SteamSdkError(
            "UPSTREAM_ERROR",
            f"Unable to fetch wishlist for {sid_str}: unexpected response. Ensure the wishlist is public or provide a valid api_key.",
        )

    def get_steam_live_deals(self, **filters: Any) -> dict[str, Any]:
        params: dict[str, Any] = {"region": filters.pop("region", None) or "cn"}
        for key in ("sort", "page", "size", "minDiscount", "maxPrice", "q"):
            value = filters.get(key)
            if value is not None:
                params[key] = value
        data = self._get_json(f"{self.steam_live_base_url}/api/deals?{urlencode(params)}")
        items = data.get("items") if isinstance(data, dict) else []
        return {
            "total": (data or {}).get("total", 0),
            "page": (data or {}).get("page", filters.get("page") or 1),
            "size": (data or {}).get("size", filters.get("size") or len(items or [])),
            "items": items or [],
        }

    def get_steam_live_game(self, appid: int) -> dict[str, Any]:
        aid = _validate_appid(appid)
        data = self._get_json(f"{self.steam_live_base_url}/api/game/{aid}")
        if not data or data.get("error") or data.get("appid") is None:
            raise SteamSdkError("NOT_FOUND", f"SteamLive game not found: {aid}", status=404)
        return {
            "appid": data.get("appid", aid),
            "title": data.get("title") or "",
            "titleCn": data.get("titleCn") or data.get("title") or "",
            "header": data.get("header") or "",
            "priceLocal": data.get("priceLocal"),
            "priceCny": data.get("priceCny"),
            "originalLocal": data.get("originalLocal"),
            "originalCny": data.get("originalCny"),
            "discount": data.get("discount") or 0,
            "lowestCny": data.get("lowestCny"),
            "lowestRegion": data.get("lowestRegion"),
            "low": data.get("low"),
            "isFree": bool(data.get("isFree")),
            "discountEnd": data.get("discountEnd"),
            "rating": data.get("rating"),
            "players": data.get("players"),
            "steamUrl": data.get("steamUrl") or f"https://store.steampowered.com/app/{aid}/",
            "raw": data,
        }

    def get_steam_live_search(self, query: str) -> dict[str, Any]:
        if not isinstance(query, str) or not query.strip():
            raise SteamSdkError("INVALID_INPUT", "get_steam_live_search requires a non-empty query string")
        q = query.strip()
        data = self._get_json(f"{self.steam_live_base_url}/api/search?q={quote(q)}")
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            items = data.get("items") or []
        else:
            items = []
        return {"query": q, "items": items}

    def get_steam_live_home(self, region: str | None = None) -> Any:
        r = region or "cn"
        return self._get_json(f"{self.steam_live_base_url}/api/home?region={quote(r)}")
