// Package steamsdk provides a unified Go client for Steam Web API, Steam Store API,
// and the SteamLive price/deal data service. It has zero third-party dependencies.
package steamsdk

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"
	"time"
)

const (
	defaultSteamLiveBaseURL = "https://hub.leansoftx.com/steamlive"
	defaultStoreBaseURL     = "https://store.steampowered.com/api"
	defaultStoreFrontBase   = "https://store.steampowered.com"
	defaultWebAPIBaseURL    = "https://api.steampowered.com"
	defaultUserAgent        = "steam-sdk/0.1 (+https://github.com/steamplus-kit/steam-sdk)"
	maxRetryAfter           = 3 * time.Second
)

// Error codes returned in *Error.Code.
const (
	ErrCodeInvalidInput  = "INVALID_INPUT"
	ErrCodeNotFound      = "NOT_FOUND"
	ErrCodeMissingAPIKey = "MISSING_API_KEY"
	ErrCodeHTTPError     = "HTTP_ERROR"
	ErrCodeTimeout       = "TIMEOUT"
	ErrCodeUpstreamError = "UPSTREAM_ERROR"
)

// Error is the structured error type returned by Client methods.
type Error struct {
	Code    string
	Message string
	Status  int
	Cause   error
}

func (e *Error) Error() string {
	if e.Status != 0 {
		return fmt.Sprintf("steamsdk: %s (status=%d): %s", e.Code, e.Status, e.Message)
	}
	return fmt.Sprintf("steamsdk: %s: %s", e.Code, e.Message)
}

func (e *Error) Unwrap() error { return e.Cause }

// Client is a Steam data client safe for concurrent use.
type Client struct {
	apiKey           string
	steamID          string
	cc               string
	lang             string
	steamLiveBaseURL string
	httpClient       *http.Client
	retries          int
	userAgent        string
	storeBaseURL     string
	storeFrontBase   string
	webAPIBaseURL    string
}

// Option configures a Client.
type Option func(*Client)

// WithAPIKey sets the Steam Web API key (defaults to STEAM_API_KEY env).
func WithAPIKey(key string) Option {
	return func(c *Client) { c.apiKey = key }
}

// WithSteamID sets the default SteamID64 (defaults to STEAM_USER_ID or STEAM_ID env).
func WithSteamID(steamID string) Option {
	return func(c *Client) { c.steamID = steamID }
}

// WithSteamLiveBaseURL sets the SteamLive API base URL prefix.
func WithSteamLiveBaseURL(baseURL string) Option {
	return func(c *Client) {
		if strings.TrimSpace(baseURL) != "" {
			c.steamLiveBaseURL = strings.TrimRight(strings.TrimSpace(baseURL), "/")
		}
	}
}

// WithHTTPClient sets a custom *http.Client (for timeouts, proxies, or custom transports).
func WithHTTPClient(hc *http.Client) Option {
	return func(c *Client) {
		if hc != nil {
			c.httpClient = hc
		}
	}
}

// WithCC sets the Steam store country/currency code (default "cn").
func WithCC(cc string) Option {
	return func(c *Client) {
		if strings.TrimSpace(cc) != "" {
			c.cc = cc
		}
	}
}

// WithLanguage sets the store content language (default "schinese").
func WithLanguage(lang string) Option {
	return func(c *Client) {
		if strings.TrimSpace(lang) != "" {
			c.lang = lang
		}
	}
}

// WithRetries sets the number of retries on HTTP 429/5xx and transient network errors (default 2).
func WithRetries(n int) Option {
	return func(c *Client) {
		if n >= 0 {
			c.retries = n
		}
	}
}

// NewClient creates a Client with sensible defaults and applies options in order.
func NewClient(opts ...Option) *Client {
	c := &Client{
		apiKey:           os.Getenv("STEAM_API_KEY"),
		steamID:          firstNonEmpty(os.Getenv("STEAM_USER_ID"), os.Getenv("STEAM_ID")),
		cc:               "cn",
		lang:             "schinese",
		steamLiveBaseURL: firstNonEmpty(os.Getenv("STEAMLIVE_BASE_URL"), defaultSteamLiveBaseURL),
		httpClient:       &http.Client{Timeout: 10 * time.Second},
		retries:          2,
		userAgent:        defaultUserAgent,
		storeBaseURL:     defaultStoreBaseURL,
		storeFrontBase:   defaultStoreFrontBase,
		webAPIBaseURL:    defaultWebAPIBaseURL,
	}
	c.steamLiveBaseURL = strings.TrimRight(c.steamLiveBaseURL, "/")
	for _, opt := range opts {
		if opt != nil {
			opt(c)
		}
	}
	c.steamLiveBaseURL = strings.TrimRight(c.steamLiveBaseURL, "/")
	return c
}

func firstNonEmpty(vals ...string) string {
	for _, v := range vals {
		if strings.TrimSpace(v) != "" {
			return strings.TrimSpace(v)
		}
	}
	return ""
}

func validateAppID(appid int) error {
	if appid <= 0 {
		return &Error{Code: ErrCodeInvalidInput, Message: fmt.Sprintf("invalid appid %d: must be a positive integer", appid)}
	}
	return nil
}

func retryAfterDuration(h http.Header) time.Duration {
	ra := strings.TrimSpace(h.Get("Retry-After"))
	if ra == "" {
		return 0
	}
	if secs, err := strconv.Atoi(ra); err == nil && secs >= 0 {
		d := time.Duration(secs) * time.Second
		if d > maxRetryAfter {
			return maxRetryAfter
		}
		return d
	}
	if t, err := http.ParseTime(ra); err == nil {
		d := time.Until(t)
		if d < 0 {
			return 0
		}
		if d > maxRetryAfter {
			return maxRetryAfter
		}
		return d
	}
	return 0
}

func (c *Client) getJSON(ctx context.Context, rawURL string, out any) error {
	var lastErr error
	for attempt := 0; ; attempt++ {
		req, err := http.NewRequestWithContext(ctx, http.MethodGet, rawURL, nil)
		if err != nil {
			return &Error{Code: ErrCodeInvalidInput, Message: "invalid request URL: " + err.Error(), Cause: err}
		}
		req.Header.Set("User-Agent", c.userAgent)
		req.Header.Set("Accept", "application/json")

		resp, err := c.httpClient.Do(req)
		if err != nil {
			if ctx.Err() != nil {
				return &Error{Code: ErrCodeTimeout, Message: "request cancelled or timed out: " + ctx.Err().Error(), Cause: err}
			}
			var ne interface{ Timeout() bool }
			isTimeout := errors.As(err, &ne) && ne.Timeout()
			if attempt < c.retries {
				lastErr = err
				if sleepCtx(ctx, backoffDuration(attempt, 0)) != nil {
					break
				}
				continue
			}
			if isTimeout {
				return &Error{Code: ErrCodeTimeout, Message: "request timed out for " + rawURL, Cause: err}
			}
			return &Error{Code: ErrCodeUpstreamError, Message: "network error for " + rawURL + ": " + err.Error(), Cause: err}
		}

		body, readErr := io.ReadAll(io.LimitReader(resp.Body, 16<<20))
		resp.Body.Close()
		if readErr != nil {
			return &Error{Code: ErrCodeUpstreamError, Message: "failed to read response body: " + readErr.Error(), Cause: readErr}
		}

		if resp.StatusCode == http.StatusNotFound {
			return &Error{Code: ErrCodeNotFound, Status: resp.StatusCode, Message: "resource not found: " + rawURL}
		}

		retryable := resp.StatusCode == http.StatusTooManyRequests || resp.StatusCode >= 500
		if resp.StatusCode < 200 || resp.StatusCode >= 300 {
			if retryable && attempt < c.retries {
				snippet := string(body)
				if len(snippet) > 200 {
					snippet = snippet[:200]
				}
				lastErr = &Error{Code: ErrCodeHTTPError, Status: resp.StatusCode, Message: fmt.Sprintf("HTTP %d: %s", resp.StatusCode, snippet)}
				if sleepCtx(ctx, backoffDuration(attempt, retryAfterDuration(resp.Header))) != nil {
					return &Error{Code: ErrCodeTimeout, Message: "context cancelled during retry backoff", Cause: ctx.Err()}
				}
				continue
			}
			snippet := string(body)
			if len(snippet) > 200 {
				snippet = snippet[:200]
			}
			return &Error{Code: ErrCodeHTTPError, Status: resp.StatusCode, Message: fmt.Sprintf("HTTP %d: %s", resp.StatusCode, snippet)}
		}

		if err := json.Unmarshal(body, out); err != nil {
			return &Error{Code: ErrCodeUpstreamError, Message: "invalid JSON from " + rawURL + ": " + err.Error(), Cause: err}
		}
		return nil
	}
	if lastErr != nil {
		var se *Error
		if errors.As(lastErr, &se) {
			return se
		}
		return &Error{Code: ErrCodeUpstreamError, Message: lastErr.Error(), Cause: lastErr}
	}
	return &Error{Code: ErrCodeUpstreamError, Message: "request failed after retries"}
}

func backoffDuration(attempt int, retryAfter time.Duration) time.Duration {
	if retryAfter > 0 {
		if retryAfter > maxRetryAfter {
			return maxRetryAfter
		}
		return retryAfter
	}
	d := time.Duration(250*(1<<minInt(attempt, 4))) * time.Millisecond
	if d > maxRetryAfter {
		return maxRetryAfter
	}
	return d
}

func minInt(a, b int) int {
	if a < b {
		return a
	}
	return b
}

func sleepCtx(ctx context.Context, d time.Duration) error {
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-t.C:
		return nil
	}
}

func addQuery(base string, params url.Values) string {
	sep := "?"
	if strings.Contains(base, "?") {
		sep = "&"
	}
	return base + sep + params.Encode()
}
