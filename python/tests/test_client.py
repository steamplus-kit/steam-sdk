"""Unit tests for steam_sdk client and module-level functions (100% offline via fake opener)."""

from __future__ import annotations

import io
import json
import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import steam_sdk
from steam_sdk import SteamClient, SteamSdkError


class FakeResponse:
    def __init__(self, payload, status: int = 200, headers: dict | None = None) -> None:
        self._raw = json.dumps(payload).encode("utf-8") if isinstance(payload, (dict, list)) else payload
        self.status = status
        self.headers = headers or {}

    def read(self) -> bytes:
        return self._raw


class FakeOpener:
    def __init__(self) -> None:
        self.routes = {}
        self.requests = []

    def add(self, needle: str, payload, status: int = 200, headers: dict | None = None) -> None:
        self.routes.setdefault(needle, []).append((payload, status, headers))

    def open(self, req, timeout=None):
        url = req.full_url
        self.requests.append(url)
        for needle, queue in self.routes.items():
            if needle in url:
                item = queue.pop(0) if len(queue) > 1 else queue[0]
                payload, status, headers = item
                if isinstance(payload, Exception):
                    raise payload
                if status >= 400:
                    raise HTTPError(url, status, "err", headers or {}, io.BytesIO(json.dumps(payload).encode()))
                return FakeResponse(payload, status, headers)
        raise AssertionError(f"Unexpected URL requested by test: {url}")


def make_client(opener, **kwargs) -> SteamClient:
    kwargs.setdefault("api_key", "")
    kwargs.setdefault("steam_live_base_url", "http://live.local/steamlive")
    kwargs.setdefault("retries", 1)
    return SteamClient(opener=opener, **kwargs)


class ClientTests(unittest.TestCase):
    def test_get_app_details_and_not_found(self) -> None:
        opener = FakeOpener()
        opener.add("appids=550", {
            "550": {"success": True, "data": {
                "type": "game", "name": "Left 4 Dead 2", "is_free": False,
                "header_image": "h", "short_description": "s", "developers": ["Valve"], "publishers": ["Valve"],
                "release_date": {"date": "Nov 16, 2009"},
                "platforms": {"windows": True, "mac": True, "linux": False},
            }},
        })
        opener.add("appids=99999999", {"99999999": {"success": False}})
        client = make_client(opener)
        d = client.get_app_details(550)
        self.assertEqual(d["name"], "Left 4 Dead 2")
        self.assertEqual(d["platforms"], ["windows", "mac"])
        self.assertEqual(d["source"], "steam")

        with self.assertRaises(SteamSdkError) as ctx:
            client.get_app_details(99999999)
        self.assertEqual(ctx.exception.code, "NOT_FOUND")

    def test_invalid_appid(self) -> None:
        client = make_client(FakeOpener())
        for bad in (0, -5, "abc", True, None):
            with self.assertRaises(SteamSdkError) as ctx:
                client.get_price(bad)
            self.assertEqual(ctx.exception.code, "INVALID_INPUT")

    def test_get_price_paid_free_and_fallback(self) -> None:
        opener = FakeOpener()
        opener.add("appids=550", {"550": {"success": True, "data": {
            "is_free": False,
            "price_overview": {"currency": "CNY", "initial": 3500, "final": 700, "discount_percent": 80, "initial_formatted": "¥35", "final_formatted": "¥7"},
        }}})
        opener.add("appids=730", {"730": {"success": True, "data": {"is_free": True}}})
        opener.add("appids=666", {"666": {"success": False}})
        opener.add("/api/game/666", {"appid": 666, "isFree": False, "priceCny": 12.5, "originalCny": 25, "discount": 50})
        client = make_client(opener)

        paid = client.get_price(550)
        self.assertEqual(paid["final"], 7.0)
        self.assertEqual(paid["initial"], 35.0)
        self.assertEqual(paid["source"], "steam")

        free = client.get_price(730)
        self.assertTrue(free["isFree"])
        self.assertEqual(free["final"], 0)

        fallback = client.get_price(666)
        self.assertEqual(fallback["source"], "steamlive")
        self.assertEqual(fallback["final"], 12.5)

    def test_get_price_history(self) -> None:
        opener = FakeOpener()
        opener.add("/api/game/550", {
            "appid": 550, "priceLocal": 7, "priceCny": 7, "originalLocal": 35,
            "discount": 80, "lowestCny": 7, "lowestRegion": "cn",
            "low": {"cny": 7, "region": "cn", "at": 1700000000000}, "prices": [{"region": "cn"}],
        })
        hist = make_client(opener).get_price_history(550)
        self.assertEqual(hist["currency"], "CNY")
        self.assertTrue(hist["isHistoricalLow"])
        self.assertEqual(hist["lowestAt"], 1700000000000)
        self.assertEqual(hist["source"], "steamlive")

    def test_get_player_count(self) -> None:
        opener = FakeOpener()
        opener.add("GetNumberOfCurrentPlayers", {"response": {"player_count": 123456}})
        pc = make_client(opener).get_player_count(730)
        self.assertEqual(pc["playerCount"], 123456)
        self.assertEqual(pc["appid"], 730)

    def test_achievements_player_and_global_fallback(self) -> None:
        opener = FakeOpener()
        opener.add("GetPlayerAchievements", {"playerstats": {"success": True, "achievements": [
            {"apiname": "A", "name": "A", "achieved": 1, "unlocktime": 1},
            {"apiname": "B", "name": "B", "achieved": 0},
        ]}})
        opener.add("GetGlobalAchievementPercentagesForApp", {"achievementpercentages": {"achievements": [{"name": "A", "percent": "12.5"}]}})

        c_key = make_client(opener, api_key="secret", steam_id="76561198000000000")
        p = c_key.get_achievements(730)
        self.assertEqual(p["mode"], "player")
        self.assertEqual(p["percentage"], 50.0)

        c_no = make_client(opener)
        g = c_no.get_achievements(730)
        self.assertEqual(g["mode"], "global")
        self.assertEqual(g["achievements"], [{"name": "A", "percent": 12.5}])

        ga = c_no.get_global_achievements(730)
        self.assertEqual(ga["achievements"][0]["percent"], 12.5)

    def test_owned_games_requires_api_key(self) -> None:
        opener = FakeOpener()
        opener.add("GetOwnedGames", {"response": {"game_count": 1, "games": [
            {"appid": 550, "name": "L4D2", "playtime_forever": 120, "playtime_2weeks": 0, "img_icon_url": "i"}
        ]}})
        with self.assertRaises(SteamSdkError) as ctx:
            make_client(opener).get_owned_games("76561198000000000")
        self.assertEqual(ctx.exception.code, "MISSING_API_KEY")

        owned = make_client(opener, api_key="k").get_owned_games("76561198000000000")
        self.assertEqual(owned["gameCount"], 1)
        self.assertEqual(owned["games"][0]["playtimeForever"], 120)

    def test_wishlist_key_object_and_array(self) -> None:
        sid = "76561198000000000"
        op1 = FakeOpener()
        op1.add("GetWishlist/v1", {"response": {"items": [{"appid": 1, "priority": 1, "date_added": 10}]}})
        self.assertEqual(make_client(op1, api_key="k").get_wishlist(sid)["items"][0]["appid"], 1)

        op2 = FakeOpener()
        op2.add("wishlistdata", {"550": {"priority": 2, "date_added": 20}})
        items2 = make_client(op2).get_wishlist(sid)["items"]
        self.assertEqual(items2, [{"appid": 550, "priority": 2, "dateAdded": 20}])

        op3 = FakeOpener()
        op3.add("wishlistdata", [{"appid": 730, "priority": 0, "date_added": 30}])
        items3 = make_client(op3).get_wishlist(sid)["items"]
        self.assertEqual(items3, [{"appid": 730, "priority": 0, "dateAdded": 30}])

        op4 = FakeOpener()
        op4.add("wishlistdata", "<html>login</html>")
        with self.assertRaises(SteamSdkError):
            make_client(op4).get_wishlist(sid)

    def test_steam_live_endpoints_and_module_functions(self) -> None:
        opener = FakeOpener()
        opener.add("/api/deals?", {"total": 42, "page": 1, "size": 2, "items": [{"appid": 550}]})
        opener.add("/api/game/550", {"appid": 550, "title": "L4D2", "titleCn": "求生之路2", "priceLocal": 7, "priceCny": 7, "isFree": False})
        opener.add("/api/search?", {"q": "left", "items": [{"appid": 550, "name": "Left 4 Dead 2"}]})
        opener.add("/api/home?", {"region": "cn", "featured": []})
        client = make_client(opener)

        deals = steam_sdk.get_steam_live_deals(client=client, region="cn", minDiscount=50)
        self.assertEqual(deals["total"], 42)
        game = steam_sdk.get_steam_live_game(550, client=client)
        self.assertEqual(game["titleCn"], "求生之路2")
        search = steam_sdk.get_steam_live_search("left", client=client)
        self.assertEqual(search["items"][0]["appid"], 550)
        home = steam_sdk.get_steam_live_home("cn", client=client)
        self.assertEqual(home["region"], "cn")

    def test_module_level_kwargs_opener(self) -> None:
        opener = FakeOpener()
        opener.add("appids=550", {"550": {"success": True, "data": {
            "is_free": False, "price_overview": {"currency": "CNY", "initial": 3500, "final": 700, "discount_percent": 80}
        }}})
        price = steam_sdk.get_price(550, opener=opener, api_key="")
        self.assertEqual(price["final"], 7)

    def test_http_500_retry_and_exhaustion_and_timeout(self) -> None:
        class RetryOpener:
            def __init__(self):
                self.count = 0

            def open(self, req, timeout=None):
                self.count += 1
                if self.count < 2:
                    raise HTTPError(req.full_url, 500, "err", {"Retry-After": "0"}, io.BytesIO(b"{}"))
                return FakeResponse({"response": {"player_count": 5}})

        ro = RetryOpener()
        res = make_client(ro, retries=1).get_player_count(730)
        self.assertEqual(res["playerCount"], 5)
        self.assertEqual(ro.count, 2)

        class Fail500:
            def open(self, req, timeout=None):
                raise HTTPError(req.full_url, 503, "down", {}, io.BytesIO(b"{}"))

        with self.assertRaises(SteamSdkError) as ctx:
            make_client(Fail500(), retries=1).get_player_count(730)
        self.assertEqual(ctx.exception.code, "HTTP_ERROR")
        self.assertEqual(ctx.exception.status, 503)

        class TimeoutOpener:
            def open(self, req, timeout=None):
                raise TimeoutError("timed out")

        with self.assertRaises(SteamSdkError) as ctx2:
            make_client(TimeoutOpener(), retries=0).get_player_count(730)
        self.assertEqual(ctx2.exception.code, "TIMEOUT")

        class URLOpenError:
            def open(self, req, timeout=None):
                raise URLError("connection refused")

        with self.assertRaises(SteamSdkError) as ctx3:
            make_client(URLOpenError(), retries=0).get_player_count(730)
        self.assertEqual(ctx3.exception.code, "UPSTREAM_ERROR")


if __name__ == "__main__":
    unittest.main()
