# steam-sdk

[![CI](https://github.com/steamplus-kit/steam-sdk/actions/workflows/ci.yml/badge.svg)](https://github.com/steamplus-kit/steam-sdk/actions/workflows/ci.yml)
[![npm version](https://img.shields.io/npm/v/steam-sdk.svg)](https://www.npmjs.com/package/steam-sdk)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)

**Steam 数据统一访问 SDK：TypeScript / Go / Python 三语言绑定与统一数据层。**

A unified, zero-runtime-dependency Steam data SDK with TypeScript (Node.js ESM), Go, and Python bindings, integrating Steam Web API, Steam Storefront API, and the SteamLive price/deal service.

## 特性 / Features

- **三语言统一语义**：Node.js（纯 ESM、零运行时依赖、无构建步骤）、Go（纯标准库）、Python（纯标准库 `urllib`）。
- **双数据源**：直连 Steam 官方接口 + [SteamLive](https://github.com/steamplus-kit) 跨区价格 / 促销 / 史低服务。
- **开箱即用与优雅降级**：无 API Key 时仍可用游戏详情、现价、在线人数、全球成就达成率、愿望单（公开资料）和 SteamLive 全部接口；`getAchievements` 无 Key 自动降级全球达成率。
- **生产级健壮性**：统一超时（`timeoutMs`）、对 `429/5xx` 指数退避重试（尊重 `Retry-After`，上限 3 秒）、统一 `SteamSdkError` 错误码。

## 安装 / Installation

当前立即可用的公开安装方式（从 GitHub tag 或 Release tarball 安装）：

```bash
# 方式一：直接从 GitHub tag 安装（推荐，已验证可用）
npm install github:steamplus-kit/steam-sdk#v0.1.0

# 方式二：从 GitHub Release 打包好的 tarball 安装
npm install https://github.com/steamplus-kit/steam-sdk/releases/download/v0.1.0/steam-sdk-0.1.0.tgz
```

npm registry 在线安装命令（待 npm registry 发布后可使用——当前账号启用了 2FA，需维护者提供 OTP 或 Automation token 执行 `npm publish --access public` 后生效）：

```bash
# 待 npm registry 发布（steam-sdk@0.1.0）后可用：
npm install steam-sdk
```

要求 Node.js >= 18（使用全局 `fetch`）。纯 ESM 包：

```js
import { createSteamSdk, getPrice, getPlayerCount, getSteamLiveGame } from 'steam-sdk';
```

## API 一览（12 个方法）

所有函数均为 `async`，最后一个参数可选 `options`。也可通过 `createSteamSdk(options)` 创建绑定公共参数（含 `steamId`）的实例。

| 方法 | 参数 | 返回摘要 | 需要 Key | 数据源 |
|---|---|---|---|---|
| `getAppDetails(appid, options?)` | 游戏 AppID | `{ appid, name, isFree, type, headerImage, shortDescription, developers, publishers, releaseDate, platforms, source:'steam' }` | 否 | Steam Store `appdetails` |
| `getPrice(appid, options?)` | 游戏 AppID | `{ appid, cc, currency, initial, final, discountPercent, isFree, formattedFinal, formattedInitial, source }` | 否 | Steam `price_overview`（`success:false` 自动降级 SteamLive） |
| `getPriceHistory(appid, options?)` | 游戏 AppID | `{ appid, currency:'CNY', currentPrice, originalPrice, discountPercent, lowestPrice, lowestRegion, lowestAt, isHistoricalLow, prices, source:'steamlive' }` | 否 | SteamLive `/api/game/<appid>` |
| `getPlayerCount(appid, options?)` | 游戏 AppID | `{ appid, playerCount, fetchedAt }` | 否 | Steam `GetNumberOfCurrentPlayers/v1` |
| `getAchievements(appid, steamId?, options?)` | AppID + SteamID64 | `{ appid, steamId, mode:'player'|'global', total, unlocked, percentage, achievements }` | 否（无 Key 降级全球） | `GetPlayerAchievements/v1` / 全球达成率 v2 |
| `getGlobalAchievements(appid, options?)` | 游戏 AppID | `{ appid, achievements:[{ name, percent }] }` | 否 | Steam 全球成就达成率 v2 |
| `getOwnedGames(steamId?, options?)` | SteamID64 | `{ steamId, gameCount, games:[{ appid, name, playtimeForever, playtime2Weeks, imgIconUrl }] }` | **是**（无 Key 抛 `MISSING_API_KEY`） | `GetOwnedGames/v0001` |
| `getWishlist(steamId?, options?)` | SteamID64 | `{ steamId, items:[{ appid, priority, dateAdded }] }` | 否（有 Key 优先官方接口） | `GetWishlist/v1` / 公开 `wishlistdata` |
| `getSteamLiveDeals(options?)` | 支持 `region,sort,page,size,minDiscount,maxPrice,q` | `{ total, page, size, items }` | 否 | SteamLive `/api/deals` |
| `getSteamLiveGame(appid, options?)` | 游戏 AppID | `{ appid, title, titleCn, header, priceLocal, priceCny, originalLocal, originalCny, discount, lowestCny, lowestRegion, low, isFree, discountEnd, rating, players, steamUrl, raw }` | 否 | SteamLive `/api/game/<appid>` |
| `getSteamLiveSearch(query, options?)` | 搜索关键词 | `{ query, items }` | 否 | SteamLive `/api/search?q=` |
| `getSteamLiveHome(options?)` | 支持 `region` | SteamLive `/api/home` 原始聚合数据 | 否 | SteamLive `/api/home` |

## 快速上手示例（Node ESM）

```js
import { createSteamSdk } from 'steam-sdk';

const steam = createSteamSdk({
  apiKey: process.env.STEAM_API_KEY, // 可选；也可通过环境变量 STEAM_API_KEY 提供
  steamId: process.env.STEAM_USER_ID, // 可选；绑定后 getOwnedGames()/getAchievements(550) 可省略 steamId
});

const price = await steam.getPrice(550);
console.log(`${price.final} 元（原价 ${price.initial} 元，折扣 ${price.discountPercent}%）`);

const players = await steam.getPlayerCount(730);
console.log(`CS2 当前在线：${players.playerCount}`);

const live = await steam.getSteamLiveGame(550, {
  steamLiveBaseUrl: 'http://127.0.0.1:19001/steamlive',
});
console.log(`${live.titleCn} 史低：¥${live.lowestCny}（${live.lowestRegion} 区）`);

const history = await steam.getPriceHistory(550, { steamLiveBaseUrl: 'http://127.0.0.1:19001/steamlive' });
console.log(`是否史低：${history.isHistoricalLow}`);
```

## 通用选项 / Options

| 字段 | 默认值 | 说明 |
|---|---|---|
| `apiKey` | `process.env.STEAM_API_KEY` | Steam Web API Key（[申请地址](https://steamcommunity.com/dev/apikey)），库与玩家个人成就接口需要 |
| `steamId` | `process.env.STEAM_USER_ID \|\| process.env.STEAM_ID` | 17 位 SteamID64 |
| `cc` | `'cn'` | 价格货币地区代码（如 `cn`、`us`、`hk`） |
| `lang` | `'schinese'` | 商店详情语言 |
| `steamLiveBaseUrl` | `process.env.STEAMLIVE_BASE_URL \|\| 'https://hub.leansoftx.com/steamlive'` | SteamLive 服务前缀（末尾 `/` 会自动去除） |
| `timeoutMs` | `10000` | 单次请求超时毫秒数（超时抛 `TIMEOUT`） |
| `retries` | `2` | 对 `429` / `5xx` 的最大重试次数（退避并尊重 `Retry-After`，单次等待上限 3s） |
| `fetch` | `globalThis.fetch` | 自定义 fetch 实现（方便测试注入 mock） |

### 价格单位约定（重要）

所有返回中的 `price` / `initial` / `final` / `currentPrice` / `originalPrice` / `lowestPrice` 均为**货币主单位数值**（例如 `7` 表示 ¥7.00）。Steam 原始 `price_overview` 的“分”已在内部除以 100，切勿再除以 100。`getPriceHistory` 的金额统一为 CNY（`currency: 'CNY'`）。

### 错误处理

失败统一抛出 `SteamSdkError`（`instanceof SteamSdkError` 可用），包含 `.code` 与 `.status`：

- `INVALID_INPUT`：非法 appid（非正整数）、空搜索词、缺少必需的 steamId 等
- `NOT_FOUND`：游戏不存在（Steam `success:false` 且 SteamLive 补价也失败，或上游 404）
- `MISSING_API_KEY`：如 `getOwnedGames` 未配置 API Key
- `HTTP_ERROR`：HTTP 非 2xx（含重试后仍失败的 `429/5xx`），`.status` 为 HTTP 状态码
- `TIMEOUT`：请求超过 `timeoutMs`
- `UPSTREAM_ERROR`：网络连接失败、返回非 JSON 或上游数据结构异常

## 多语言子目录

本仓库同时提供 Go 与 Python 实现（与 TypeScript 保持同一接口契约、相同的价格主单位约定）：

### Go SDK — [`./go/`](./go/README.md)

```bash
go get github.com/steamplus-kit/steam-sdk/go@v0.1.0
```

```go
import steamsdk "github.com/steamplus-kit/steam-sdk/go"

client := steamsdk.NewClient(steamsdk.WithCC("cn"))
price, err := client.GetPrice(ctx, 550)
if err == nil {
    fmt.Printf("现价 %.2f 元（主单位 float64）\n", *price.Final)
}
history, err := client.GetPriceHistory(ctx, 550)
if err == nil {
    fmt.Printf("史低 %.2f，当前是否史低: %v\n", *history.LowestPrice, history.IsHistoricalLow)
}
```

### Python SDK — [`./python/`](./python/README.md)

```bash
pip install ./python  # PyPI 项目名 steamplus-steam-sdk，导入包名 steam_sdk
```

```python
import steam_sdk

price = steam_sdk.get_price(550)
print(f"现价 {price['final']} 元")  # 金额为主单位（元）

# 也可使用客户端类与纯函数 tools 子包（迁移自 steam-python-tools，MIT 归属见 python/LICENSE.steam-python-tools）
client = steam_sdk.SteamClient(api_key="...", steam_id="76561198000000000")
owned = client.get_owned_games()

from steam_sdk.tools import analyze_library, build_prompt
report = analyze_library(owned["games"])
prompt = build_prompt(report)
```


## 测试 / Testing

```bash
# 单元测试（全部使用注入 mock fetch，不依赖外网）
npm test

# 真实接口冒烟测试（访问 Steam 官方接口与 SteamLive；默认本机 http://127.0.0.1:19001/steamlive，可用 STEAMLIVE_LOCAL_URL 覆盖）
npm run test:live

# Go 测试
cd go && go test ./...

# Python 测试
python -m unittest discover -s python/tests
```

## 生态项目 / Ecosystem

- [steam-price-alert](https://github.com/steamplus-kit/steam-price-alert)：基于 SteamLive 的促销 / 降价 / 免费游戏订阅推送服务
- [steam-mcp-server](https://github.com/steamplus-kit/steam-mcp-server)：让 Claude / Cursor 等 AI Agent 直接查询 Steam 数据
- [steamplus](https://github.com/steamplus-kit/steamplus)：SteamPlus 命令行工具（Go）

## License

MIT — Copyright (c) 2027 steamplus-kit。Python `steam_sdk/tools` 部分代码迁移自 `steam-python-tools`（MIT License），详见 `python/LICENSE.steam-python-tools`。
