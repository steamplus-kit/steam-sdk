package steamsdk

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func newTestClient(t *testing.T, handler http.Handler, opts ...Option) (*Client, func()) {
	t.Helper()
	srv := httptest.NewServer(handler)
	baseOpts := []Option{
		WithSteamLiveBaseURL(srv.URL + "/steamlive"),
		WithHTTPClient(&http.Client{Timeout: 2 * time.Second}),
	}
	baseOpts = append(baseOpts, opts...)
	c := NewClient(baseOpts...)
	c.storeBaseURL = srv.URL + "/api"
	c.storeFrontBase = srv.URL
	c.webAPIBaseURL = srv.URL
	return c, srv.Close
}

func writeJSON(w http.ResponseWriter, status int, body any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(body)
}

func TestGetAppDetailsAndPrice(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/api/appdetails", func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Query().Get("appids") {
		case "550":
			writeJSON(w, 200, map[string]any{"550": map[string]any{"success": true, "data": map[string]any{
				"type": "game", "name": "Left 4 Dead 2", "is_free": false,
				"header_image": "img", "short_description": "desc",
				"developers": []string{"Valve"}, "publishers": []string{"Valve"},
				"release_date":   map[string]any{"date": "2009-11-17"},
				"platforms":      map[string]any{"windows": true, "mac": true, "linux": false},
				"price_overview": map[string]any{"currency": "CNY", "initial": 3500, "final": 700, "discount_percent": 80, "initial_formatted": "¥ 35.00", "final_formatted": "¥ 7.00"},
			}}})
		case "730":
			writeJSON(w, 200, map[string]any{"730": map[string]any{"success": true, "data": map[string]any{"is_free": true, "name": "CS2"}}})
		default:
			writeJSON(w, 200, map[string]any{"999999": map[string]any{"success": false}})
		}
	})
	mux.HandleFunc("/steamlive/api/game/999999", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 200, map[string]any{"error": "not_found", "appid": 999999})
	})

	c, cleanup := newTestClient(t, mux)
	defer cleanup()
	ctx := context.Background()

	d, err := c.GetAppDetails(ctx, 550)
	if err != nil {
		t.Fatalf("GetAppDetails err: %v", err)
	}
	if d.Name != "Left 4 Dead 2" || d.Source != "steam" || len(d.Platforms) != 2 {
		t.Fatalf("unexpected details: %+v", d)
	}

	p, err := c.GetPrice(ctx, 550)
	if err != nil {
		t.Fatalf("GetPrice err: %v", err)
	}
	if p.Final == nil || *p.Final != 7 || p.Initial == nil || *p.Initial != 35 || p.Source != "steam" {
		t.Fatalf("unexpected price: %+v", p)
	}

	freeP, err := c.GetPrice(ctx, 730)
	if err != nil || !freeP.IsFree || freeP.Final == nil || *freeP.Final != 0 {
		t.Fatalf("unexpected free price: %+v err=%v", freeP, err)
	}

	_, err = c.GetAppDetails(ctx, 999999)
	var se *Error
	if !errors.As(err, &se) || se.Code != ErrCodeNotFound {
		t.Fatalf("expected NOT_FOUND, got %v", err)
	}
	_, err = c.GetPrice(ctx, 999999)
	if !errors.As(err, &se) || se.Code != ErrCodeNotFound {
		t.Fatalf("expected NOT_FOUND for price, got %v", err)
	}
	_, err = c.GetPlayerCount(ctx, -1)
	if !errors.As(err, &se) || se.Code != ErrCodeInvalidInput {
		t.Fatalf("expected INVALID_INPUT, got %v", err)
	}
}

func TestGetPriceSteamLiveFallback(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/api/appdetails", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 200, map[string]any{"550": map[string]any{"success": false}})
	})
	mux.HandleFunc("/steamlive/api/game/550", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 200, map[string]any{"appid": 550, "isFree": false, "priceCny": 7, "originalCny": 35, "discount": 80})
	})
	c, cleanup := newTestClient(t, mux)
	defer cleanup()
	p, err := c.GetPrice(context.Background(), 550)
	if err != nil {
		t.Fatalf("fallback err: %v", err)
	}
	if p.Source != "steamlive" || *p.Final != 7 || *p.Initial != 35 {
		t.Fatalf("unexpected fallback price: %+v", p)
	}
}

func TestPlayerCountPriceHistoryAndSteamLiveEndpoints(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/ISteamUserStats/GetNumberOfCurrentPlayers/v1/", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 200, map[string]any{"response": map[string]any{"player_count": 1153152, "result": 1}})
	})
	mux.HandleFunc("/steamlive/api/game/550", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 200, map[string]any{
			"appid": 550, "title": "Left 4 Dead 2", "titleCn": "求生之路2",
			"priceLocal": 7, "priceCny": 7, "originalLocal": 35, "originalCny": 35,
			"discount": 80, "lowestCny": 7, "lowestRegion": "cn",
			"low":    map[string]any{"cny": 7, "region": "cn", "at": 1798655415082},
			"prices": []map[string]any{{"region": "cn", "priceCny": 7}},
		})
	})
	mux.HandleFunc("/steamlive/api/deals", func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Query().Get("region") != "us" {
			t.Errorf("expected region=us query, got %s", r.URL.RawQuery)
		}
		writeJSON(w, 200, map[string]any{"total": 5, "page": 1, "size": 1, "items": []map[string]any{{"appid": 550}}})
	})
	mux.HandleFunc("/steamlive/api/search", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 200, map[string]any{"q": r.URL.Query().Get("q"), "items": []map[string]any{{"appid": 550, "name": "Left 4 Dead 2"}}})
	})
	mux.HandleFunc("/steamlive/api/home", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 200, map[string]any{"region": r.URL.Query().Get("region")})
	})

	c, cleanup := newTestClient(t, mux)
	defer cleanup()
	ctx := context.Background()

	pc, err := c.GetPlayerCount(ctx, 730)
	if err != nil || pc.PlayerCount != 1153152 {
		t.Fatalf("player count err: %v %+v", err, pc)
	}

	ph, err := c.GetPriceHistory(ctx, 550)
	if err != nil || !ph.IsHistoricalLow || ph.LowestAt == nil || ph.CurrentPrice == nil || *ph.CurrentPrice != 7 {
		t.Fatalf("price history err: %v %+v", err, ph)
	}

	g, err := c.GetSteamLiveGame(ctx, 550)
	if err != nil || g.TitleCn != "求生之路2" || g.Raw["appid"] != float64(550) {
		t.Fatalf("live game err: %v %+v", err, g)
	}

	deals, err := c.GetSteamLiveDeals(ctx, map[string]string{"region": "us", "size": "1"})
	if err != nil || deals.Total != 5 || len(deals.Items) != 1 {
		t.Fatalf("deals err: %v %+v", err, deals)
	}

	sr, err := c.GetSteamLiveSearch(ctx, "left")
	if err != nil || sr.Query != "left" || len(sr.Items) != 1 {
		t.Fatalf("search err: %v %+v", err, sr)
	}
	if _, err := c.GetSteamLiveSearch(ctx, " "); err == nil {
		t.Fatal("expected INVALID_INPUT for empty search")
	}

	home, err := c.GetSteamLiveHome(ctx)
	if err != nil || home["region"] != "cn" {
		t.Fatalf("home err: %v %+v", err, home)
	}
}

func TestAchievementsOwnedGamesAndWishlist(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/ISteamUserStats/GetPlayerAchievements/v1/", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 200, map[string]any{"playerstats": map[string]any{
			"success": true,
			"achievements": []map[string]any{
				{"apiname": "A1", "name": "First", "achieved": 1, "unlocktime": 100},
				{"apiname": "A2", "name": "Second", "achieved": 0},
			},
		}})
	})
	mux.HandleFunc("/ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2/", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 200, map[string]any{"achievementpercentages": map[string]any{
			"achievements": []map[string]any{{"name": "A1", "percent": "41.7"}},
		}})
	})
	mux.HandleFunc("/IPlayerService/GetOwnedGames/v0001/", func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Query().Get("include_appinfo") != "1" || r.URL.Query().Get("include_played_free_games") != "1" {
			t.Errorf("missing flags in owned games query: %s", r.URL.RawQuery)
		}
		writeJSON(w, 200, map[string]any{"response": map[string]any{
			"game_count": 1,
			"games":      []map[string]any{{"appid": 550, "name": "L4D2", "playtime_forever": 600, "playtime_2weeks": 30, "img_icon_url": "icon"}},
		}})
	})
	mux.HandleFunc("/IPlayerService/GetWishlist/v1/", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 200, map[string]any{"response": map[string]any{"items": []map[string]any{{"appid": 550, "priority": 1, "date_added": 200}}}})
	})
	mux.HandleFunc("/wishlist/profiles/76561198000000000/wishlistdata/", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 200, map[string]any{"730": map[string]any{"priority": 2, "date_added": 300}})
	})

	cNoKey, cleanup1 := newTestClient(t, mux, WithAPIKey(""))
	defer cleanup1()
	cKey, cleanup2 := newTestClient(t, mux, WithAPIKey("test-key"), WithSteamID("76561198000000000"))
	defer cleanup2()
	ctx := context.Background()

	globalAch, err := cNoKey.GetAchievements(ctx, 730)
	if err != nil || globalAch.Mode != "global" || globalAch.Achievements[0].Percent != 41.7 {
		t.Fatalf("global achievements fallback err: %v %+v", err, globalAch)
	}

	ga, err := cNoKey.GetGlobalAchievements(ctx, 730)
	if err != nil || len(ga.Achievements) != 1 {
		t.Fatalf("GetGlobalAchievements err: %v", err)
	}

	playerAch, err := cKey.GetAchievements(ctx, 730)
	if err != nil || playerAch.Mode != "player" || playerAch.Unlocked != 1 || playerAch.Percentage != 50 {
		t.Fatalf("player achievements err: %v %+v", err, playerAch)
	}

	_, err = cNoKey.GetOwnedGames(ctx, "76561198000000000")
	var se *Error
	if !errors.As(err, &se) || se.Code != ErrCodeMissingAPIKey {
		t.Fatalf("expected MISSING_API_KEY, got %v", err)
	}

	owned, err := cKey.GetOwnedGames(ctx)
	if err != nil || owned.GameCount != 1 || owned.Games[0].PlaytimeForever != 600 {
		t.Fatalf("owned games err: %v %+v", err, owned)
	}

	wl, err := cKey.GetWishlist(ctx)
	if err != nil || len(wl.Items) != 1 || wl.Items[0].AppID != 550 {
		t.Fatalf("wishlist err: %v %+v", err, wl)
	}

	wlPub, err := cNoKey.GetWishlist(ctx, "76561198000000000")
	if err != nil || len(wlPub.Items) != 1 || wlPub.Items[0].AppID != 730 {
		t.Fatalf("public wishlist err: %v %+v", err, wlPub)
	}

	wlArrSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 200, []map[string]any{{"appid": 440, "priority": 5, "date_added": 999}})
	}))
	defer wlArrSrv.Close()
	cArr := NewClient(WithSteamLiveBaseURL(wlArrSrv.URL), WithAPIKey(""))
	cArr.storeFrontBase = wlArrSrv.URL
	wlArr, err := cArr.GetWishlist(ctx, "76561198000000000")
	if err != nil || wlArr.Items[0].AppID != 440 {
		t.Fatalf("array wishlist err: %v %+v", err, wlArr)
	}
}

func TestRetryOn500AndHTTPErrorCode(t *testing.T) {
	var calls int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		n := atomic.AddInt32(&calls, 1)
		if n <= 2 {
			w.Header().Set("Retry-After", "10")
			writeJSON(w, 500, map[string]string{"error": "boom"})
			return
		}
		writeJSON(w, 200, map[string]any{"response": map[string]any{"player_count": 99}})
	}))
	defer srv.Close()

	c := NewClient(WithHTTPClient(srv.Client()), WithRetries(2))
	c.webAPIBaseURL = srv.URL
	start := time.Now()
	pc, err := c.GetPlayerCount(context.Background(), 730)
	if err != nil || pc.PlayerCount != 99 {
		t.Fatalf("expected success after retries, got %v", err)
	}
	if elapsed := time.Since(start); elapsed > 8*time.Second || elapsed < 5*time.Second {
		t.Fatalf("Retry-After should be capped at 3s per retry (~6s total for 2 retries), took %v", elapsed)
	}

	srv500 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 503, map[string]string{"error": "down"})
	}))
	defer srv500.Close()
	c2 := NewClient(WithRetries(1))
	c2.webAPIBaseURL = srv500.URL
	_, err = c2.GetPlayerCount(context.Background(), 730)
	var se *Error
	if !errors.As(err, &se) || se.Code != ErrCodeHTTPError || se.Status != 503 {
		t.Fatalf("expected HTTP_ERROR 503, got %v", err)
	}
	if strings.TrimSpace(se.Message) == "" {
		t.Fatal("expected non-empty error message")
	}
}
