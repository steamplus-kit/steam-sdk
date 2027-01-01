package steamsdk

import (
	"context"
	"encoding/json"
	"fmt"
	"net/url"
	"strconv"
	"strings"
	"time"
)

// AppDetails is normalized Steam store app metadata.
type AppDetails struct {
	AppID            int      `json:"appid"`
	Name             string   `json:"name"`
	IsFree           bool     `json:"isFree"`
	Type             string   `json:"type"`
	HeaderImage      string   `json:"headerImage"`
	ShortDescription string   `json:"shortDescription"`
	Developers       []string `json:"developers"`
	Publishers       []string `json:"publishers"`
	ReleaseDate      string   `json:"releaseDate"`
	Platforms        []string `json:"platforms"`
	Source           string   `json:"source"`
}

// PriceResult holds a current price in major currency units (e.g. CNY yuan, not fen).
type PriceResult struct {
	AppID            int      `json:"appid"`
	CC               string   `json:"cc"`
	Currency         string   `json:"currency"`
	Initial          *float64 `json:"initial"`
	Final            *float64 `json:"final"`
	DiscountPercent  int      `json:"discountPercent"`
	IsFree           bool     `json:"isFree"`
	FormattedFinal   string   `json:"formattedFinal"`
	FormattedInitial string   `json:"formattedInitial"`
	Source           string   `json:"source"`
}

// PriceHistoryResult holds SteamLive price and all-time-low information (CNY).
type PriceHistoryResult struct {
	AppID           int              `json:"appid"`
	Currency        string           `json:"currency"`
	CurrentPrice    *float64         `json:"currentPrice"`
	OriginalPrice   *float64         `json:"originalPrice"`
	DiscountPercent float64          `json:"discountPercent"`
	LowestPrice     *float64         `json:"lowestPrice"`
	LowestRegion    string           `json:"lowestRegion"`
	LowestAt        *int64           `json:"lowestAt"`
	IsHistoricalLow bool             `json:"isHistoricalLow"`
	Prices          []map[string]any `json:"prices"`
	Source          string           `json:"source"`
}

// PlayerCountResult holds current concurrent players.
type PlayerCountResult struct {
	AppID       int    `json:"appid"`
	PlayerCount int64  `json:"playerCount"`
	FetchedAt   string `json:"fetchedAt"`
}

// AchievementItem represents either a player achievement or a global achievement percentage.
type AchievementItem struct {
	Name        string  `json:"name"`
	DisplayName string  `json:"displayName,omitempty"`
	Achieved    bool    `json:"achieved,omitempty"`
	UnlockTime  int64   `json:"unlockTime,omitempty"`
	Percent     float64 `json:"percent,omitempty"`
	Description string  `json:"description,omitempty"`
}

// AchievementsResult is returned by GetAchievements in either player or global mode.
type AchievementsResult struct {
	AppID        int               `json:"appid"`
	SteamID      string            `json:"steamId,omitempty"`
	Mode         string            `json:"mode"`
	Total        int               `json:"total"`
	Unlocked     int               `json:"unlocked"`
	Percentage   float64           `json:"percentage"`
	Achievements []AchievementItem `json:"achievements"`
}

// GlobalAchievementsResult holds global achievement unlock percentages.
type GlobalAchievementsResult struct {
	AppID        int               `json:"appid"`
	Achievements []AchievementItem `json:"achievements"`
}

// OwnedGame is a simplified owned game entry.
type OwnedGame struct {
	AppID           int    `json:"appid"`
	Name            string `json:"name"`
	PlaytimeForever int64  `json:"playtimeForever"`
	Playtime2Weeks  int64  `json:"playtime2Weeks"`
	ImgIconURL      string `json:"imgIconUrl"`
}

// OwnedGamesResult wraps a player's owned games.
type OwnedGamesResult struct {
	SteamID   string      `json:"steamId"`
	GameCount int         `json:"gameCount"`
	Games     []OwnedGame `json:"games"`
}

// WishlistItem is a single wishlist entry.
type WishlistItem struct {
	AppID     int `json:"appid"`
	Priority  int `json:"priority"`
	DateAdded int `json:"dateAdded"`
}

// WishlistResult wraps a player's wishlist.
type WishlistResult struct {
	SteamID string         `json:"steamId"`
	Items   []WishlistItem `json:"items"`
}

// SteamLiveDealsResult wraps paginated SteamLive deals.
type SteamLiveDealsResult struct {
	Total int              `json:"total"`
	Page  int              `json:"page"`
	Size  int              `json:"size"`
	Items []map[string]any `json:"items"`
}

// SteamLiveGame is a normalized SteamLive game record.
type SteamLiveGame struct {
	AppID         int            `json:"appid"`
	Title         string         `json:"title"`
	TitleCn       string         `json:"titleCn"`
	Header        string         `json:"header"`
	PriceLocal    *float64       `json:"priceLocal"`
	PriceCny      *float64       `json:"priceCny"`
	OriginalLocal *float64       `json:"originalLocal"`
	OriginalCny   *float64       `json:"originalCny"`
	Discount      float64        `json:"discount"`
	LowestCny     *float64       `json:"lowestCny"`
	LowestRegion  string         `json:"lowestRegion"`
	Low           map[string]any `json:"low"`
	IsFree        bool           `json:"isFree"`
	DiscountEnd   *int64         `json:"discountEnd"`
	Rating        *float64       `json:"rating"`
	Players       *int64         `json:"players"`
	SteamURL      string         `json:"steamUrl"`
	Raw           map[string]any `json:"raw"`
}

// SteamLiveSearchResult holds search results from SteamLive.
type SteamLiveSearchResult struct {
	Query string           `json:"query"`
	Items []map[string]any `json:"items"`
}

func (c *Client) fetchStoreEntry(ctx context.Context, appid int) (bool, map[string]any, error) {
	u := fmt.Sprintf("%s/appdetails?appids=%d&cc=%s&l=%s", c.storeBaseURL, appid, url.QueryEscape(c.cc), url.QueryEscape(c.lang))
	var raw map[string]json.RawMessage
	if err := c.getJSON(ctx, u, &raw); err != nil {
		return false, nil, err
	}
	entryRaw, ok := raw[strconv.Itoa(appid)]
	if !ok {
		return false, nil, nil
	}
	var entry struct {
		Success bool           `json:"success"`
		Data    map[string]any `json:"data"`
	}
	if err := json.Unmarshal(entryRaw, &entry); err != nil {
		return false, nil, &Error{Code: ErrCodeUpstreamError, Message: "unexpected appdetails entry: " + err.Error(), Cause: err}
	}
	return entry.Success, entry.Data, nil
}

// GetAppDetails fetches normalized Steam store metadata for an appid.
func (c *Client) GetAppDetails(ctx context.Context, appid int) (*AppDetails, error) {
	if err := validateAppID(appid); err != nil {
		return nil, err
	}
	ok, d, err := c.fetchStoreEntry(ctx, appid)
	if err != nil {
		return nil, err
	}
	if !ok || d == nil {
		return nil, &Error{Code: ErrCodeNotFound, Status: 404, Message: fmt.Sprintf("Steam app not found: %d", appid)}
	}
	str := func(k string) string {
		s, _ := d[k].(string)
		return s
	}
	strSlice := func(k string) []string {
		out := []string{}
		if arr, ok := d[k].([]any); ok {
			for _, v := range arr {
				if s, ok := v.(string); ok {
					out = append(out, s)
				}
			}
		}
		return out
	}
	isFree, _ := d["is_free"].(bool)
	typ := str("type")
	if typ == "" {
		typ = "game"
	}
	releaseDate := ""
	if rd, ok := d["release_date"].(map[string]any); ok {
		releaseDate, _ = rd["date"].(string)
	}
	platforms := []string{}
	if p, ok := d["platforms"].(map[string]any); ok {
		for _, name := range []string{"windows", "mac", "linux"} {
			if b, ok := p[name].(bool); ok && b {
				platforms = append(platforms, name)
			}
		}
	}
	return &AppDetails{
		AppID:            appid,
		Name:             str("name"),
		IsFree:           isFree,
		Type:             typ,
		HeaderImage:      str("header_image"),
		ShortDescription: str("short_description"),
		Developers:       strSlice("developers"),
		Publishers:       strSlice("publishers"),
		ReleaseDate:      releaseDate,
		Platforms:        platforms,
		Source:           "steam",
	}, nil
}

func floatPtr(v float64) *float64 { return &v }

func numPtr(m map[string]any, keys ...string) *float64 {
	for _, k := range keys {
		if v, ok := m[k].(float64); ok {
			return floatPtr(v)
		}
	}
	return nil
}

// GetPrice returns current price in major currency units (Steam cents divided by 100).
// Falls back to SteamLive with source "steamlive" when Steam reports success:false.
func (c *Client) GetPrice(ctx context.Context, appid int) (*PriceResult, error) {
	if err := validateAppID(appid); err != nil {
		return nil, err
	}
	ok, d, err := c.fetchStoreEntry(ctx, appid)
	if err != nil {
		return nil, err
	}
	if !ok || d == nil {
		live, liveErr := c.GetSteamLiveGame(ctx, appid)
		if liveErr != nil || c.steamLiveBaseURL == "" {
			return nil, &Error{Code: ErrCodeNotFound, Status: 404, Message: fmt.Sprintf("Steam app not found: %d", appid)}
		}
		final := float64(0)
		initial := float64(0)
		disc := live.Discount
		if !live.IsFree {
			if live.PriceCny != nil {
				final = *live.PriceCny
			} else if live.PriceLocal != nil {
				final = *live.PriceLocal
			}
			initial = final
			if live.OriginalCny != nil {
				initial = *live.OriginalCny
			} else if live.OriginalLocal != nil {
				initial = *live.OriginalLocal
			}
		} else {
			disc = 0
		}
		return &PriceResult{
			AppID:            appid,
			CC:               c.cc,
			Currency:         "CNY",
			Initial:          floatPtr(initial),
			Final:            floatPtr(final),
			DiscountPercent:  int(disc),
			IsFree:           live.IsFree,
			FormattedFinal:   fmt.Sprintf("¥%.2f", final),
			FormattedInitial: fmt.Sprintf("¥%.2f", initial),
			Source:           "steamlive",
		}, nil
	}
	isFree, _ := d["is_free"].(bool)
	po, _ := d["price_overview"].(map[string]any)
	if isFree || po == nil {
		cur := "CNY"
		if po != nil {
			if s, ok := po["currency"].(string); ok && s != "" {
				cur = s
			}
		}
		ff := "Free"
		if po != nil {
			if s, ok := po["final_formatted"].(string); ok {
				ff = s
			}
		}
		return &PriceResult{
			AppID: appid, CC: c.cc, Currency: cur,
			Initial: floatPtr(0), Final: floatPtr(0), DiscountPercent: 0,
			IsFree: true, FormattedFinal: ff, Source: "steam",
		}, nil
	}
	cur, _ := po["currency"].(string)
	if cur == "" {
		cur = "CNY"
	}
	var initial, final *float64
	if v, ok := po["initial"].(float64); ok {
		initial = floatPtr(v / 100)
	}
	if v, ok := po["final"].(float64); ok {
		final = floatPtr(v / 100)
	}
	disc := 0
	if v, ok := po["discount_percent"].(float64); ok {
		disc = int(v)
	}
	ff, _ := po["final_formatted"].(string)
	ifo, _ := po["initial_formatted"].(string)
	return &PriceResult{
		AppID: appid, CC: c.cc, Currency: cur,
		Initial: initial, Final: final, DiscountPercent: disc,
		IsFree: false, FormattedFinal: ff, FormattedInitial: ifo, Source: "steam",
	}, nil
}

// GetPriceHistory returns SteamLive CNY price and historical-low metadata.
func (c *Client) GetPriceHistory(ctx context.Context, appid int) (*PriceHistoryResult, error) {
	if err := validateAppID(appid); err != nil {
		return nil, err
	}
	if c.steamLiveBaseURL == "" {
		return nil, &Error{Code: ErrCodeUpstreamError, Message: "steamLiveBaseURL is not configured"}
	}
	var raw map[string]any
	if err := c.getJSON(ctx, fmt.Sprintf("%s/api/game/%d", c.steamLiveBaseURL, appid), &raw); err != nil {
		return nil, err
	}
	if raw == nil || raw["error"] != nil || raw["appid"] == nil {
		return nil, &Error{Code: ErrCodeNotFound, Status: 404, Message: fmt.Sprintf("SteamLive game not found: %d", appid)}
	}
	current := numPtr(raw, "priceCny", "priceLocal")
	lowest := numPtr(raw, "lowestCny")
	lowestRegion, _ := raw["lowestRegion"].(string)
	var lowestAt *int64
	if lowMap, ok := raw["low"].(map[string]any); ok {
		if lowest == nil {
			if cny, ok := lowMap["cny"].(float64); ok {
				lowest = floatPtr(cny)
			}
		}
		if lowestRegion == "" {
			lowestRegion, _ = lowMap["region"].(string)
		}
		if at, ok := lowMap["at"].(float64); ok {
			v := int64(at)
			lowestAt = &v
		}
	}
	prices := []map[string]any{}
	if arr, ok := raw["prices"].([]any); ok {
		for _, p := range arr {
			if m, ok := p.(map[string]any); ok {
				prices = append(prices, m)
			}
		}
	}
	disc := 0.0
	if v, ok := raw["discount"].(float64); ok {
		disc = v
	}
	isLow := lowest != nil && current != nil && *current <= *lowest
	return &PriceHistoryResult{
		AppID: appid, Currency: "CNY",
		CurrentPrice: current, OriginalPrice: numPtr(raw, "originalCny", "originalLocal"),
		DiscountPercent: disc, LowestPrice: lowest, LowestRegion: lowestRegion,
		LowestAt: lowestAt, IsHistoricalLow: isLow, Prices: prices, Source: "steamlive",
	}, nil
}

// GetPlayerCount fetches current concurrent players (no API key required).
func (c *Client) GetPlayerCount(ctx context.Context, appid int) (*PlayerCountResult, error) {
	if err := validateAppID(appid); err != nil {
		return nil, err
	}
	u := fmt.Sprintf("%s/ISteamUserStats/GetNumberOfCurrentPlayers/v1/?appid=%d", c.webAPIBaseURL, appid)
	var body struct {
		Response struct {
			PlayerCount *int64 `json:"player_count"`
		} `json:"response"`
	}
	if err := c.getJSON(ctx, u, &body); err != nil {
		return nil, err
	}
	if body.Response.PlayerCount == nil {
		return nil, &Error{Code: ErrCodeUpstreamError, Message: fmt.Sprintf("Steam did not return player_count for appid %d", appid)}
	}
	return &PlayerCountResult{
		AppID: appid, PlayerCount: *body.Response.PlayerCount,
		FetchedAt: time.Now().UTC().Format(time.RFC3339),
	}, nil
}

func (c *Client) resolveSteamID(steamID []string) string {
	if len(steamID) > 0 && strings.TrimSpace(steamID[0]) != "" {
		return strings.TrimSpace(steamID[0])
	}
	return c.steamID
}

func (c *Client) fetchGlobalAchievements(ctx context.Context, appid int) ([]AchievementItem, error) {
	u := fmt.Sprintf("%s/ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2/?gameid=%d", c.webAPIBaseURL, appid)
	// Percent may be string or number; decode with map fallback for robustness.
	var rawMap struct {
		AchievementPercentages struct {
			Achievements []map[string]any `json:"achievements"`
		} `json:"achievementpercentages"`
	}
	if err := c.getJSON(ctx, u, &rawMap); err != nil {
		return nil, err
	}
	if rawMap.AchievementPercentages.Achievements == nil {
		return nil, &Error{Code: ErrCodeUpstreamError, Message: fmt.Sprintf("Steam returned no global achievement data for appid %d", appid)}
	}
	out := make([]AchievementItem, 0, len(rawMap.AchievementPercentages.Achievements))
	for _, a := range rawMap.AchievementPercentages.Achievements {
		name, _ := a["name"].(string)
		var pct float64
		switch v := a["percent"].(type) {
		case float64:
			pct = v
		case string:
			pct, _ = strconv.ParseFloat(v, 64)
		}
		out = append(out, AchievementItem{Name: name, Percent: pct})
	}
	return out, nil
}

// GetAchievements returns player achievements when apiKey and steamID are present,
// and automatically falls back to global achievement percentages otherwise.
func (c *Client) GetAchievements(ctx context.Context, appid int, steamID ...string) (*AchievementsResult, error) {
	if err := validateAppID(appid); err != nil {
		return nil, err
	}
	sid := c.resolveSteamID(steamID)
	if c.apiKey != "" && sid != "" {
		u := addQuery(c.webAPIBaseURL+"/ISteamUserStats/GetPlayerAchievements/v1/", url.Values{
			"appid": {strconv.Itoa(appid)}, "steamid": {sid}, "key": {c.apiKey}, "l": {c.lang},
		})
		var body struct {
			PlayerStats struct {
				Success      bool   `json:"success"`
				Error        string `json:"error"`
				Achievements []struct {
					APIName     string `json:"apiname"`
					Name        string `json:"name"`
					Achieved    int    `json:"achieved"`
					UnlockTime  int64  `json:"unlocktime"`
					Description string `json:"description"`
				} `json:"achievements"`
			} `json:"playerstats"`
		}
		if err := c.getJSON(ctx, u, &body); err == nil && body.PlayerStats.Success && body.PlayerStats.Achievements != nil {
			items := make([]AchievementItem, 0, len(body.PlayerStats.Achievements))
			unlocked := 0
			for _, a := range body.PlayerStats.Achievements {
				ach := a.Achieved == 1
				if ach {
					unlocked++
				}
				items = append(items, AchievementItem{
					Name: a.APIName, DisplayName: a.Name, Achieved: ach,
					UnlockTime: a.UnlockTime, Description: a.Description,
				})
			}
			pct := 0.0
			if len(items) > 0 {
				pct = float64(int(float64(unlocked)/float64(len(items))*10000+0.5)) / 100
			}
			return &AchievementsResult{
				AppID: appid, SteamID: sid, Mode: "player", Total: len(items),
				Unlocked: unlocked, Percentage: pct, Achievements: items,
			}, nil
		}
	}
	global, err := c.fetchGlobalAchievements(ctx, appid)
	if err != nil {
		return nil, err
	}
	return &AchievementsResult{
		AppID: appid, SteamID: sid, Mode: "global", Total: len(global),
		Unlocked: 0, Percentage: 0, Achievements: global,
	}, nil
}

// GetGlobalAchievements returns global achievement unlock percentages (no key required).
func (c *Client) GetGlobalAchievements(ctx context.Context, appid int) (*GlobalAchievementsResult, error) {
	if err := validateAppID(appid); err != nil {
		return nil, err
	}
	items, err := c.fetchGlobalAchievements(ctx, appid)
	if err != nil {
		return nil, err
	}
	return &GlobalAchievementsResult{AppID: appid, Achievements: items}, nil
}

// GetOwnedGames fetches a player's owned games (requires API key).
func (c *Client) GetOwnedGames(ctx context.Context, steamID ...string) (*OwnedGamesResult, error) {
	if c.apiKey == "" {
		return nil, &Error{Code: ErrCodeMissingAPIKey, Message: "GetOwnedGames requires a Steam Web API key (use WithAPIKey or STEAM_API_KEY)"}
	}
	sid := c.resolveSteamID(steamID)
	if sid == "" {
		return nil, &Error{Code: ErrCodeInvalidInput, Message: "GetOwnedGames requires a steamID (pass argument, WithSteamID, or STEAM_USER_ID)"}
	}
	u := addQuery(c.webAPIBaseURL+"/IPlayerService/GetOwnedGames/v0001/", url.Values{
		"key": {c.apiKey}, "steamid": {sid}, "include_appinfo": {"1"}, "include_played_free_games": {"1"}, "format": {"json"},
	})
	var body struct {
		Response struct {
			GameCount *int `json:"game_count"`
			Games     []struct {
				AppID           int    `json:"appid"`
				Name            string `json:"name"`
				PlaytimeForever int64  `json:"playtime_forever"`
				Playtime2Weeks  int64  `json:"playtime_2weeks"`
				ImgIconURL      string `json:"img_icon_url"`
			} `json:"games"`
		} `json:"response"`
	}
	if err := c.getJSON(ctx, u, &body); err != nil {
		return nil, err
	}
	if body.Response.Games == nil {
		return nil, &Error{Code: ErrCodeUpstreamError, Message: "unable to retrieve owned games; verify SteamID and profile game-details privacy settings"}
	}
	games := make([]OwnedGame, 0, len(body.Response.Games))
	for _, g := range body.Response.Games {
		games = append(games, OwnedGame{
			AppID: g.AppID, Name: g.Name, PlaytimeForever: g.PlaytimeForever,
			Playtime2Weeks: g.Playtime2Weeks, ImgIconURL: g.ImgIconURL,
		})
	}
	count := len(games)
	if body.Response.GameCount != nil {
		count = *body.Response.GameCount
	}
	return &OwnedGamesResult{SteamID: sid, GameCount: count, Games: games}, nil
}

func parseWishlistPayload(raw json.RawMessage) ([]WishlistItem, bool) {
	var arr []struct {
		AppID     int `json:"appid"`
		Priority  int `json:"priority"`
		DateAdded int `json:"date_added"`
	}
	if err := json.Unmarshal(raw, &arr); err == nil {
		items := make([]WishlistItem, 0, len(arr))
		for _, it := range arr {
			if it.AppID != 0 {
				items = append(items, WishlistItem{AppID: it.AppID, Priority: it.Priority, DateAdded: it.DateAdded})
			}
		}
		return items, true
	}
	var obj map[string]json.RawMessage
	if err := json.Unmarshal(raw, &obj); err != nil || obj == nil {
		return nil, false
	}
	if inner, ok := obj["items"]; ok {
		return parseWishlistPayload(inner)
	}
	items := []WishlistItem{}
	for k, v := range obj {
		id, err := strconv.Atoi(k)
		if err != nil || id <= 0 {
			continue
		}
		var fields struct {
			AppID     int `json:"appid"`
			Priority  int `json:"priority"`
			DateAdded int `json:"date_added"`
		}
		if err := json.Unmarshal(v, &fields); err != nil {
			continue
		}
		if fields.AppID != 0 {
			id = fields.AppID
		}
		items = append(items, WishlistItem{AppID: id, Priority: fields.Priority, DateAdded: fields.DateAdded})
	}
	return items, true
}

// GetWishlist fetches a player's wishlist via GetWishlist/v1 (with key) and falls back to public wishlistdata.
func (c *Client) GetWishlist(ctx context.Context, steamID ...string) (*WishlistResult, error) {
	sid := c.resolveSteamID(steamID)
	if sid == "" {
		return nil, &Error{Code: ErrCodeInvalidInput, Message: "GetWishlist requires a steamID (pass argument, WithSteamID, or STEAM_USER_ID)"}
	}
	if c.apiKey != "" {
		u := addQuery(c.webAPIBaseURL+"/IPlayerService/GetWishlist/v1/", url.Values{
			"key": {c.apiKey}, "steamid": {sid}, "format": {"json"},
		})
		var body struct {
			Response struct {
				Items json.RawMessage `json:"items"`
			} `json:"response"`
		}
		if err := c.getJSON(ctx, u, &body); err == nil && len(body.Response.Items) > 0 {
			if items, ok := parseWishlistPayload(body.Response.Items); ok {
				return &WishlistResult{SteamID: sid, Items: items}, nil
			}
		}
	}

	pubURL := fmt.Sprintf("%s/wishlist/profiles/%s/wishlistdata/", c.storeFrontBase, url.PathEscape(sid))
	var raw json.RawMessage
	if err := c.getJSON(ctx, pubURL, &raw); err == nil {
		if items, ok := parseWishlistPayload(raw); ok {
			return &WishlistResult{SteamID: sid, Items: items}, nil
		}
	}
	return nil, &Error{Code: ErrCodeUpstreamError, Message: fmt.Sprintf("unable to fetch wishlist for %s via Steam Web API and public endpoint; ensure profile wishlist is public or supply a valid API key", sid)}
}

// GetSteamLiveDeals fetches paginated deals from SteamLive. Optional params map keys:
// region, sort, page, size, minDiscount, maxPrice, q.
func (c *Client) GetSteamLiveDeals(ctx context.Context, params ...map[string]string) (*SteamLiveDealsResult, error) {
	if c.steamLiveBaseURL == "" {
		return nil, &Error{Code: ErrCodeUpstreamError, Message: "steamLiveBaseURL is not configured"}
	}
	q := url.Values{}
	q.Set("region", "cn")
	if len(params) > 0 {
		for k, v := range params[0] {
			if v != "" {
				q.Set(k, v)
			}
		}
	}
	var body struct {
		Total int              `json:"total"`
		Page  int              `json:"page"`
		Size  int              `json:"size"`
		Items []map[string]any `json:"items"`
	}
	if err := c.getJSON(ctx, c.steamLiveBaseURL+"/api/deals?"+q.Encode(), &body); err != nil {
		return nil, err
	}
	if body.Items == nil {
		body.Items = []map[string]any{}
	}
	return &SteamLiveDealsResult{Total: body.Total, Page: body.Page, Size: body.Size, Items: body.Items}, nil
}

// GetSteamLiveGame fetches a normalized SteamLive game record.
func (c *Client) GetSteamLiveGame(ctx context.Context, appid int) (*SteamLiveGame, error) {
	if err := validateAppID(appid); err != nil {
		return nil, err
	}
	if c.steamLiveBaseURL == "" {
		return nil, &Error{Code: ErrCodeUpstreamError, Message: "steamLiveBaseURL is not configured"}
	}
	var raw map[string]any
	if err := c.getJSON(ctx, fmt.Sprintf("%s/api/game/%d", c.steamLiveBaseURL, appid), &raw); err != nil {
		return nil, err
	}
	if raw == nil || raw["error"] != nil || raw["appid"] == nil {
		return nil, &Error{Code: ErrCodeNotFound, Status: 404, Message: fmt.Sprintf("SteamLive game not found: %d", appid)}
	}
	id := int(numVal(raw["appid"]))
	if id == 0 {
		id = appid
	}
	str := func(k string) string {
		s, _ := raw[k].(string)
		return s
	}
	isFree, _ := raw["isFree"].(bool)
	steamURL := str("steamUrl")
	if steamURL == "" {
		steamURL = fmt.Sprintf("https://store.steampowered.com/app/%d/", id)
	}
	var discountEnd *int64
	if v, ok := raw["discountEnd"].(float64); ok {
		n := int64(v)
		discountEnd = &n
	}
	var players *int64
	if v, ok := raw["players"].(float64); ok {
		n := int64(v)
		players = &n
	}
	lowMap, _ := raw["low"].(map[string]any)
	return &SteamLiveGame{
		AppID: id, Title: str("title"), TitleCn: str("titleCn"), Header: str("header"),
		PriceLocal: numPtr(raw, "priceLocal"), PriceCny: numPtr(raw, "priceCny"),
		OriginalLocal: numPtr(raw, "originalLocal"), OriginalCny: numPtr(raw, "originalCny"),
		Discount: numVal(raw["discount"]), LowestCny: numPtr(raw, "lowestCny"),
		LowestRegion: str("lowestRegion"), Low: lowMap, IsFree: isFree,
		DiscountEnd: discountEnd, Rating: numPtr(raw, "rating"), Players: players,
		SteamURL: steamURL, Raw: raw,
	}, nil
}

func numVal(v any) float64 {
	f, _ := v.(float64)
	return f
}

// GetSteamLiveSearch searches SteamLive games by query string.
func (c *Client) GetSteamLiveSearch(ctx context.Context, query string) (*SteamLiveSearchResult, error) {
	if strings.TrimSpace(query) == "" {
		return nil, &Error{Code: ErrCodeInvalidInput, Message: "GetSteamLiveSearch requires a non-empty query"}
	}
	if c.steamLiveBaseURL == "" {
		return nil, &Error{Code: ErrCodeUpstreamError, Message: "steamLiveBaseURL is not configured"}
	}
	u := c.steamLiveBaseURL + "/api/search?q=" + url.QueryEscape(strings.TrimSpace(query))
	var body struct {
		Items []map[string]any `json:"items"`
	}
	if err := c.getJSON(ctx, u, &body); err != nil {
		return nil, err
	}
	if body.Items == nil {
		body.Items = []map[string]any{}
	}
	return &SteamLiveSearchResult{Query: strings.TrimSpace(query), Items: body.Items}, nil
}

// GetSteamLiveHome fetches SteamLive's aggregated home payload.
func (c *Client) GetSteamLiveHome(ctx context.Context, region ...string) (map[string]any, error) {
	if c.steamLiveBaseURL == "" {
		return nil, &Error{Code: ErrCodeUpstreamError, Message: "steamLiveBaseURL is not configured"}
	}
	r := "cn"
	if len(region) > 0 && strings.TrimSpace(region[0]) != "" {
		r = region[0]
	}
	out := map[string]any{}
	if err := c.getJSON(ctx, c.steamLiveBaseURL+"/api/home?region="+url.QueryEscape(r), &out); err != nil {
		return nil, err
	}
	return out, nil
}
