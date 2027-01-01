# steam_sdk — SteamPlus Python SDK

`steamplus-steam-sdk` 是 [steam-sdk](https://github.com/steamplus-kit/steam-sdk) 统一数据层契约的 Python 实现，纯标准库（`urllib.request`）零必需三方依赖，兼容 Python 3.10+。

## 安装

```bash
# 从仓库子目录直接安装
pip install ./python

# 或在克隆仓库根目录安装本地可编辑包
pip install -e ./python
```

导入包名为 `steam_sdk`，PyPI 项目名为 `steamplus-steam-sdk`（若发布到 PyPI 后可用 `pip install steamplus-steam-sdk` 安装）。

## 快速开始

### 模块级函数（12 个）

```python
import steam_sdk

price = steam_sdk.get_price(550)
# price['final'] 为货币主单位（CNY 元，如 7.0），已从 Steam 原始分自动 /100
print(price["final"], price["discountPercent"], price["source"])

players = steam_sdk.get_player_count(730)
print("CS2 在线人数:", players["playerCount"])

live = steam_sdk.get_steam_live_game(550, steam_live_base_url="https://hub.leansoftx.com/steamlive")
print(live["titleCn"], live["lowestCny"])

# 需要 Steam Web API Key 的接口（可通过环境变量 STEAM_API_KEY / STEAM_USER_ID 传入）
owned = steam_sdk.get_owned_games("76561198000000000", api_key="your-steam-api-key")
print("游戏总数:", owned["gameCount"])
```

### 使用 `SteamClient` 类

```python
from steam_sdk import SteamClient, SteamSdkError

client = SteamClient(
    api_key="your-steam-api-key",  # 可选；默认读环境变量 STEAM_API_KEY
    steam_id="76561198000000000",  # 可选；默认读 STEAM_USER_ID 或 STEAM_ID
    cc="cn",
    lang="schinese",
    steam_live_base_url="https://hub.leansoftx.com/steamlive",
    timeout=10.0,
    retries=2,
)

print(client.get_app_details(550))
print(client.get_price_history(550))  # 史低与跨区 prices
print(client.get_achievements(730))   # 有 api_key + steam_id 返回 mode='player'，否则自动降级 mode='global'

try:
    client.get_owned_games()
except SteamSdkError as exc:
    # exc.code: INVALID_INPUT / NOT_FOUND / MISSING_API_KEY / HTTP_ERROR / TIMEOUT / UPSTREAM_ERROR
    print(exc.code, exc.status, exc.message)
```

### 价格单位约定

所有 `final`、`initial`、`currentPrice`、`originalPrice`、`lowestPrice` 等金额字段均为货币**主单位**数值（例如 `7` 表示 ¥7.00）。Steam 原始 `price_overview` 的分值已内部除以 100。`get_price_history` 金额统一为 CNY。

## 模块级函数列表

- `get_app_details(appid, **opts)`
- `get_price(appid, **opts)`
- `get_price_history(appid, **opts)`
- `get_player_count(appid, **opts)`
- `get_achievements(appid, steam_id=None, **opts)`
- `get_global_achievements(appid, **opts)`
- `get_owned_games(steam_id=None, **opts)`（无 key 抛 `SteamSdkError(code="MISSING_API_KEY")`）
- `get_wishlist(steam_id=None, **opts)`（有 key 优先官方接口，降级公开 `wishlistdata`，兼容对象 keyed-by-appid 和数组）
- `get_steam_live_deals(**filters)`（支持 `region`, `sort`, `page`, `size`, `minDiscount`, `maxPrice`, `q`）
- `get_steam_live_game(appid, **opts)`
- `get_steam_live_search(query, **opts)`
- `get_steam_live_home(region="cn", **opts)`

以上函数均支持关键字参数 `client=SteamClient(...)` 复用客户端，或直接传 `api_key` / `steam_live_base_url` / `timeout` / `retries` / `opener` 等构造参数。

## `steam_sdk.tools` 工具子包

`steam_sdk.tools` 迁移自开源项目 [`steam-python-tools`](../) 的纯函数能力，并改写为纯标准库实现（不依赖 `requests` / `bs4`）：

- **价格分析**：`format_price`、`parse_date`、`first_discount_days`、`analyze_price_history`、`read_appids_from_csv`、`collect_appids`
- **SteamDB HTML 解析**（`html.parser`）：`parse_steamdb_html`、`collect_html_files`、`write_csv`
- **游戏库统计与画像 Prompt**：`analyze_library`（兼容原始 `playtime_forever` 与 SDK `playtimeForever` 字段）、`build_prompt`、`LibraryReport`

```python
from steam_sdk.tools import analyze_library, build_prompt, parse_steamdb_html

games = steam_sdk.get_owned_games()["games"]  # 也可直接传分析结果字典
report = analyze_library([{"appid": g["appid"], "name": g["name"], "playtimeForever": g["playtimeForever"]} for g in games])
print(report.total_games, report.total_hours, report.dust_rate_percent)
prompt = build_prompt(report)
```

### 代码来源与许可证说明

`python/src/steam_sdk/tools/` 下的 `price_tools.py`、`steamdb_html.py`、`library_analyzer.py` 基于 `steam-python-tools` 项目迁移与改写。原项目采用 MIT License，归属声明文件已完整保留于本目录 [`LICENSE.steam-python-tools`](./LICENSE.steam-python-tools)。

## 测试

```bash
# 在仓库根目录执行
python -m unittest discover -s python/tests -v

# 或在 python/ 子目录执行
python -m unittest discover -s tests -v
```

所有测试均通过注入 `opener` mock 完成，不访问外网。
