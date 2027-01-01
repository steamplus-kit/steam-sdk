# steam-sdk Go 客户端 (`steamsdk`)

`github.com/steamplus-kit/steam-sdk/go` 是 SteamPlus 统一数据 SDK 的 Go 实现，纯标准库零第三方依赖，提供 Steam Store、Steam Web API 与 SteamLive 价格/促销数据。

## 安装

```bash
go get github.com/steamplus-kit/steam-sdk/go@v0.1.0
```

需要 Go 1.23+。

## 快速开始

```go
package main

import (
	"context"
	"fmt"
	"log"
	"time"

	steamsdk "github.com/steamplus-kit/steam-sdk/go"
)

func main() {
	client := steamsdk.NewClient(
		steamsdk.WithAPIKey("your-steam-web-api-key"), // 可选，也可通过 STEAM_API_KEY 环境变量
		steamsdk.WithCC("cn"),
		steamsdk.WithSteamLiveBaseURL("https://hub.leansoftx.com/steamlive"),
	)

	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()

	price, err := client.GetPrice(ctx, 550)
	if err != nil {
		log.Fatal(err)
	}
	// 金额均为货币主单位（CNY 元），float64 类型：*price.Final == 7.0
	fmt.Printf("现价: %.2f 元, 折扣: %d%%\n", *price.Final, price.DiscountPercent)

	players, err := client.GetPlayerCount(ctx, 730)
	if err == nil {
		fmt.Println("CS2 在线人数:", players.PlayerCount)
	}
}
```

## 客户端选项（Option）

- `WithAPIKey(key string)` — 默认读取 `STEAM_API_KEY`
- `WithSteamID(steamID string)` — 默认读取 `STEAM_USER_ID` 或 `STEAM_ID`
- `WithSteamLiveBaseURL(url string)` — 默认 `STEAMLIVE_BASE_URL` 或 `https://hub.leansoftx.com/steamlive`
- `WithHTTPClient(hc *http.Client)` — 自定义 HTTP 客户端（默认超时 10s）
- `WithCC(cc string)` — 商店地区代码，默认 `cn`
- `WithLanguage(lang string)` — 商店语言，默认 `schinese`
- `WithRetries(n int)` — 429/5xx 重试次数，默认 `2`（尊重 `Retry-After`，上限 3s）

## 方法列表

`GetAppDetails`、`GetPrice`、`GetPriceHistory`、`GetPlayerCount`、`GetAchievements`（无 Key 自动降级全球达成率）、`GetGlobalAchievements`、`GetOwnedGames`（缺 Key 返回 `MISSING_API_KEY`）、`GetWishlist`（支持官方 API 与公开 wishlistdata 对象/数组两种格式）、`GetSteamLiveDeals`、`GetSteamLiveGame`、`GetSteamLiveSearch`、`GetSteamLiveHome`。

所有方法错误均返回 `*steamsdk.Error`（可用 `errors.As` 断言），字段 `Code` 包括：`INVALID_INPUT`、`NOT_FOUND`、`MISSING_API_KEY`、`HTTP_ERROR`、`TIMEOUT`、`UPSTREAM_ERROR`。

## 测试

```bash
cd go
go test ./...
go vet ./...
```
