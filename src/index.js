/**
 * steam-sdk — Steam 数据统一访问 SDK（纯 ESM、零运行时依赖）。
 * 支持 Steam Web API、Steam Store API 与 SteamLive 数据服务。
 */

const VERSION = '0.1.0';
const USER_AGENT = `steam-sdk/${VERSION} (+https://github.com/steamplus-kit/steam-sdk)`;
const DEFAULT_STEAMLIVE_BASE_URL = 'https://hub.leansoftx.com/steamlive';
const STORE_API = 'https://store.steampowered.com/api';
const STORE_BASE = 'https://store.steampowered.com';
const WEB_API = 'https://api.steampowered.com';
const MAX_RETRY_AFTER_MS = 3000;

export class SteamSdkError extends Error {
  /**
   * @param {string} code - INVALID_INPUT | NOT_FOUND | MISSING_API_KEY | HTTP_ERROR | TIMEOUT | UPSTREAM_ERROR
   * @param {string} message
   * @param {{ status?: number, cause?: unknown }} [extra]
   */
  constructor(code, message, extra = {}) {
    super(message, extra.cause !== undefined ? { cause: extra.cause } : undefined);
    this.name = 'SteamSdkError';
    this.code = code;
    this.status = extra.status ?? null;
  }
}

function env() {
  return (typeof process !== 'undefined' && process.env) || {};
}

function normalizeOptions(options = {}) {
  const e = env();
  const baseUrl = options.steamLiveBaseUrl ?? e.STEAMLIVE_BASE_URL ?? DEFAULT_STEAMLIVE_BASE_URL;
  return {
    ...options,
    apiKey: options.apiKey ?? e.STEAM_API_KEY,
    steamId: options.steamId ?? e.STEAM_USER_ID ?? e.STEAM_ID,
    cc: options.cc || 'cn',
    lang: options.lang || 'schinese',
    steamLiveBaseUrl: String(baseUrl || '').replace(/\/+$/, ''),
    timeoutMs: options.timeoutMs ?? 10000,
    retries: options.retries ?? 2,
    fetch: options.fetch || globalThis.fetch,
  };
}

function validateAppId(appid) {
  const n = typeof appid === 'string' && /^\d+$/.test(appid.trim()) ? Number(appid.trim()) : appid;
  if (typeof n !== 'number' || !Number.isInteger(n) || n <= 0) {
    throw new SteamSdkError('INVALID_INPUT', `Invalid Steam appid: ${String(appid)} (expected positive integer)`);
  }
  return n;
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function parseRetryAfterMs(headerValue) {
  if (!headerValue) return null;
  const seconds = Number(headerValue);
  if (Number.isFinite(seconds) && seconds >= 0) {
    return Math.min(seconds * 1000, MAX_RETRY_AFTER_MS);
  }
  const dateMs = Date.parse(headerValue);
  if (!Number.isNaN(dateMs)) {
    return Math.min(Math.max(0, dateMs - Date.now()), MAX_RETRY_AFTER_MS);
  }
  return null;
}

async function requestJson(url, options) {
  const fetchImpl = options.fetch;
  if (typeof fetchImpl !== 'function') {
    throw new SteamSdkError('UPSTREAM_ERROR', 'fetch implementation is not available');
  }
  const timeoutMs = options.timeoutMs;
  const maxRetries = Math.max(0, Number(options.retries) || 0);
  const method = options.method || 'GET';
  const headers = {
    'User-Agent': USER_AGENT,
    Accept: 'application/json',
    ...(options.headers || {}),
  };

  for (let attempt = 0; ; attempt += 1) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(new Error(`Request timed out after ${timeoutMs}ms`)), timeoutMs);

    let response;
    try {
      response = await fetchImpl(url, {
        method,
        headers,
        signal: controller.signal,
        ...(options.body !== undefined ? { body: options.body } : {}),
      });
    } catch (err) {
      clearTimeout(timer);
      const isAbort = controller.signal.aborted || err?.name === 'AbortError';
      if (attempt < maxRetries) {
        await sleep(Math.min(3000, 250 * 2 ** attempt));
        continue;
      }
      if (isAbort) {
        throw new SteamSdkError('TIMEOUT', `Request timed out after ${timeoutMs}ms: ${url}`, { cause: err });
      }
      throw new SteamSdkError('UPSTREAM_ERROR', `Network request failed for ${url}: ${err?.message || String(err)}`, {
        cause: err,
      });
    }
    clearTimeout(timer);

    if (response.status === 404) {
      throw new SteamSdkError('NOT_FOUND', `Resource not found (HTTP 404): ${url}`, { status: 404 });
    }

    const retryable = response.status === 429 || response.status >= 500;
    if (!response.ok) {
      if (retryable && attempt < maxRetries) {
        const retryAfterMs = parseRetryAfterMs(response.headers?.get?.('retry-after'));
        await sleep(retryAfterMs ?? Math.min(MAX_RETRY_AFTER_MS, 250 * 2 ** attempt));
        continue;
      }
      let detail = '';
      try {
        detail = (await response.text()).slice(0, 200);
      } catch {
        // ignore body read failures
      }
      throw new SteamSdkError(
        'HTTP_ERROR',
        `HTTP ${response.status} for ${url}${detail ? `: ${detail}` : ''}`,
        { status: response.status },
      );
    }

    try {
      return await response.json();
    } catch (err) {
      throw new SteamSdkError('UPSTREAM_ERROR', `Invalid JSON response from ${url}: ${err?.message || err}`, {
        cause: err,
      });
    }
  }
}

function resolveSteamIdArg(steamIdOrOptions, options) {
  if (steamIdOrOptions && typeof steamIdOrOptions === 'object') {
    return { steamId: undefined, options: steamIdOrOptions };
  }
  return { steamId: steamIdOrOptions, options: options || {} };
}

async function fetchAppDetailsEntry(appid, options) {
  const url = `${STORE_API}/appdetails?appids=${appid}&cc=${encodeURIComponent(options.cc)}&l=${encodeURIComponent(options.lang)}`;
  const data = await requestJson(url, options);
  return data?.[String(appid)] ?? data?.[appid] ?? null;
}

async function fetchGlobalAchievementsData(appid, options) {
  const url = `${WEB_API}/ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2/?gameid=${appid}`;
  const data = await requestJson(url, options);
  const list = data?.achievementpercentages?.achievements;
  if (!Array.isArray(list)) {
    throw new SteamSdkError('UPSTREAM_ERROR', `Steam returned no global achievement data for appid ${appid}`);
  }
  return list.map((a) => ({ name: a.name, percent: Number(a.percent) }));
}

/**
 * 获取游戏商店详情。
 * @param {number} appid
 * @param {object} [options]
 */
export async function getAppDetails(appid, options = {}) {
  const id = validateAppId(appid);
  const opts = normalizeOptions(options);
  const entry = await fetchAppDetailsEntry(id, opts);
  if (!entry || entry.success !== true || !entry.data || typeof entry.data !== 'object') {
    throw new SteamSdkError('NOT_FOUND', `Steam app not found: ${id}`, { status: 404 });
  }
  const d = entry.data;
  const platforms = [];
  if (d.platforms?.windows) platforms.push('windows');
  if (d.platforms?.mac) platforms.push('mac');
  if (d.platforms?.linux) platforms.push('linux');
  return {
    appid: id,
    name: d.name ?? '',
    isFree: Boolean(d.is_free),
    type: d.type ?? 'game',
    headerImage: d.header_image ?? '',
    shortDescription: d.short_description ?? '',
    developers: Array.isArray(d.developers) ? d.developers : [],
    publishers: Array.isArray(d.publishers) ? d.publishers : [],
    releaseDate: d.release_date?.date ?? null,
    platforms,
    source: 'steam',
  };
}

/**
 * 获取当前价格（主单位 CNY，如 7 表示 ¥7.00）。
 * 当 Steam 返回 success:false 时自动降级 SteamLive 补价（source: 'steamlive'）。
 * @param {number} appid
 * @param {object} [options]
 */
export async function getPrice(appid, options = {}) {
  const id = validateAppId(appid);
  const opts = normalizeOptions(options);
  const entry = await fetchAppDetailsEntry(id, opts);

  if (!entry || entry.success !== true || !entry.data) {
    if (opts.steamLiveBaseUrl) {
      try {
        const live = await getSteamLiveGame(id, opts);
        const final = live.isFree ? 0 : (live.priceCny ?? live.priceLocal ?? 0);
        const initial = live.isFree ? 0 : (live.originalCny ?? live.originalLocal ?? final);
        return {
          appid: id,
          cc: opts.cc,
          currency: 'CNY',
          initial,
          final,
          discountPercent: live.isFree ? 0 : (live.discount ?? 0),
          isFree: Boolean(live.isFree),
          formattedFinal: `¥${Number(final).toFixed(2)}`,
          formattedInitial: `¥${Number(initial).toFixed(2)}`,
          source: 'steamlive',
        };
      } catch {
        throw new SteamSdkError('NOT_FOUND', `Steam app not found: ${id}`, { status: 404 });
      }
    }
    throw new SteamSdkError('NOT_FOUND', `Steam app not found: ${id}`, { status: 404 });
  }

  const d = entry.data;
  const p = d.price_overview;
  if (d.is_free || !p) {
    return {
      appid: id,
      cc: opts.cc,
      currency: p?.currency || 'CNY',
      initial: 0,
      final: 0,
      discountPercent: 0,
      isFree: true,
      formattedFinal: p?.final_formatted || 'Free',
      formattedInitial: p?.initial_formatted || '',
      source: 'steam',
    };
  }
  return {
    appid: id,
    cc: opts.cc,
    currency: p.currency || 'CNY',
    initial: typeof p.initial === 'number' ? p.initial / 100 : null,
    final: typeof p.final === 'number' ? p.final / 100 : null,
    discountPercent: p.discount_percent ?? 0,
    isFree: false,
    formattedFinal: p.final_formatted || '',
    formattedInitial: p.initial_formatted || '',
    source: 'steam',
  };
}

/**
 * 获取 SteamLive 价格与史低信息（金额主单位 CNY）。
 * @param {number} appid
 * @param {object} [options]
 */
export async function getPriceHistory(appid, options = {}) {
  const id = validateAppId(appid);
  const opts = normalizeOptions(options);
  if (!opts.steamLiveBaseUrl) {
    throw new SteamSdkError('UPSTREAM_ERROR', 'steamLiveBaseUrl is required for getPriceHistory');
  }
  const data = await requestJson(`${opts.steamLiveBaseUrl}/api/game/${id}`, opts);
  if (!data || data.error || data.appid == null) {
    throw new SteamSdkError('NOT_FOUND', `SteamLive game not found: ${id}`, { status: 404 });
  }
  const currentPrice = data.priceCny ?? data.priceLocal ?? null;
  const lowestPrice = data.lowestCny ?? data.low?.cny ?? null;
  return {
    appid: id,
    currency: 'CNY',
    currentPrice,
    originalPrice: data.originalCny ?? data.originalLocal ?? null,
    discountPercent: data.discount ?? 0,
    lowestPrice,
    lowestRegion: data.lowestRegion ?? data.low?.region ?? null,
    lowestAt: data.low?.at ?? null,
    isHistoricalLow: lowestPrice != null && currentPrice != null && currentPrice <= lowestPrice,
    prices: Array.isArray(data.prices) ? data.prices : [],
    source: 'steamlive',
  };
}

/**
 * 获取当前同时在线人数（无需 API Key）。
 * @param {number} appid
 * @param {object} [options]
 */
export async function getPlayerCount(appid, options = {}) {
  const id = validateAppId(appid);
  const opts = normalizeOptions(options);
  const url = `${WEB_API}/ISteamUserStats/GetNumberOfCurrentPlayers/v1/?appid=${id}`;
  const data = await requestJson(url, opts);
  const playerCount = data?.response?.player_count;
  if (typeof playerCount !== 'number') {
    throw new SteamSdkError('UPSTREAM_ERROR', `Steam did not return player_count for appid ${id}`);
  }
  return { appid: id, playerCount, fetchedAt: new Date().toISOString() };
}

/**
 * 获取成就数据：有 apiKey 且 steamId 非空时返回玩家成就（mode:'player'），否则自动降级全球达成率（mode:'global'）。
 * @param {number} appid
 * @param {string} [steamId]
 * @param {object} [options]
 */
export async function getAchievements(appid, steamId, options = {}) {
  const id = validateAppId(appid);
  const resolvedArgs = resolveSteamIdArg(steamId, options);
  const opts = normalizeOptions(resolvedArgs.options);
  const sid = resolvedArgs.steamId ?? opts.steamId;

  if (opts.apiKey && sid && String(sid).trim()) {
    const steamIdStr = String(sid).trim();
    const url = `${WEB_API}/ISteamUserStats/GetPlayerAchievements/v1/?appid=${id}&steamid=${encodeURIComponent(steamIdStr)}&key=${encodeURIComponent(opts.apiKey)}&l=${encodeURIComponent(opts.lang)}`;
    try {
      const data = await requestJson(url, opts);
      const stats = data?.playerstats;
      if (stats && stats.success !== false && Array.isArray(stats.achievements)) {
        const achievements = stats.achievements.map((a) => ({
          name: a.apiname ?? a.name ?? '',
          displayName: a.name ?? a.apiname ?? '',
          achieved: a.achieved === 1 || a.achieved === true,
          unlockTime: a.unlocktime || null,
          description: a.description ?? '',
          icon: a.icon ?? '',
        }));
        const total = achievements.length;
        const unlocked = achievements.filter((a) => a.achieved).length;
        const percentage = total ? Number(((unlocked / total) * 100).toFixed(2)) : 0;
        return { appid: id, steamId: steamIdStr, mode: 'player', total, unlocked, percentage, achievements };
      }
    } catch {
      // Player achievements unavailable (e.g. private profile or HTTP error): fall back to global rates.
    }
  }

  const achievements = await fetchGlobalAchievementsData(id, opts);
  return {
    appid: id,
    steamId: sid ? String(sid) : null,
    mode: 'global',
    total: achievements.length,
    unlocked: 0,
    percentage: 0,
    achievements: achievements.map((a) => ({ name: a.name, percent: a.percent })),
  };
}

/**
 * 获取全球成就达成率（无需 API Key）。
 * @param {number} appid
 * @param {object} [options]
 */
export async function getGlobalAchievements(appid, options = {}) {
  const id = validateAppId(appid);
  const opts = normalizeOptions(options);
  return { appid: id, achievements: await fetchGlobalAchievementsData(id, opts) };
}

/**
 * 获取玩家已拥有游戏列表（需要 apiKey）。
 * @param {string} [steamId]
 * @param {object} [options]
 */
export async function getOwnedGames(steamId, options = {}) {
  const resolvedArgs = resolveSteamIdArg(steamId, options);
  const opts = normalizeOptions(resolvedArgs.options);
  const sid = resolvedArgs.steamId ?? opts.steamId;
  if (!opts.apiKey) {
    throw new SteamSdkError('MISSING_API_KEY', 'getOwnedGames requires a Steam Web API key (pass options.apiKey or set STEAM_API_KEY)');
  }
  if (!sid || !String(sid).trim()) {
    throw new SteamSdkError('INVALID_INPUT', 'getOwnedGames requires a steamId (pass steamId or set STEAM_USER_ID/STEAM_ID)');
  }
  const steamIdStr = String(sid).trim();
  const url = `${WEB_API}/IPlayerService/GetOwnedGames/v0001/?key=${encodeURIComponent(opts.apiKey)}&steamid=${encodeURIComponent(steamIdStr)}&include_appinfo=1&include_played_free_games=1&format=json`;
  const data = await requestJson(url, opts);
  const gamesRaw = data?.response?.games;
  if (!Array.isArray(gamesRaw)) {
    throw new SteamSdkError('UPSTREAM_ERROR', `Unable to retrieve owned games for ${steamIdStr}; check profile privacy settings and API key`);
  }
  const games = gamesRaw.map((g) => ({
    appid: g.appid,
    name: g.name ?? '',
    playtimeForever: g.playtime_forever ?? 0,
    playtime2Weeks: g.playtime_2weeks ?? 0,
    imgIconUrl: g.img_icon_url ?? '',
  }));
  return { steamId: steamIdStr, gameCount: data.response.game_count ?? games.length, games };
}

function normalizeWishlistItems(payload) {
  if (Array.isArray(payload)) {
    return payload
      .filter((item) => item && item.appid != null)
      .map((item) => ({ appid: Number(item.appid), priority: item.priority ?? 0, dateAdded: item.date_added ?? item.dateAdded ?? 0 }));
  }
  if (payload && typeof payload === 'object') {
    if (Array.isArray(payload.items)) return normalizeWishlistItems(payload.items);
    return Object.entries(payload)
      .filter(([key, value]) => value && typeof value === 'object' && /^\d+$/.test(key))
      .map(([key, value]) => ({
        appid: Number(value.appid ?? key),
        priority: value.priority ?? 0,
        dateAdded: value.date_added ?? value.dateAdded ?? 0,
      }));
  }
  return null;
}

/**
 * 获取玩家愿望单（优先 IPlayerService/GetWishlist/v1，降级公开 wishlistdata）。
 * @param {string} [steamId]
 * @param {object} [options]
 */
export async function getWishlist(steamId, options = {}) {
  const resolvedArgs = resolveSteamIdArg(steamId, options);
  const opts = normalizeOptions(resolvedArgs.options);
  const sid = resolvedArgs.steamId ?? opts.steamId;
  if (!sid || !String(sid).trim()) {
    throw new SteamSdkError('INVALID_INPUT', 'getWishlist requires a steamId (pass steamId or set STEAM_USER_ID/STEAM_ID)');
  }
  const steamIdStr = String(sid).trim();
  let lastError = null;

  if (opts.apiKey) {
    const url = `${WEB_API}/IPlayerService/GetWishlist/v1/?key=${encodeURIComponent(opts.apiKey)}&steamid=${encodeURIComponent(steamIdStr)}&format=json`;
    try {
      const data = await requestJson(url, opts);
      const items = normalizeWishlistItems(data?.response?.items ?? data?.response);
      if (items !== null) return { steamId: steamIdStr, items };
      lastError = new SteamSdkError('UPSTREAM_ERROR', `Unexpected GetWishlist response for ${steamIdStr}`);
    } catch (err) {
      lastError = err;
    }
  }

  const publicUrl = `${STORE_BASE}/wishlist/profiles/${encodeURIComponent(steamIdStr)}/wishlistdata/`;
  try {
    const data = await requestJson(publicUrl, opts);
    const items = normalizeWishlistItems(data);
    if (items !== null) return { steamId: steamIdStr, items };
    lastError = new SteamSdkError('UPSTREAM_ERROR', `Unrecognized public wishlist payload for ${steamIdStr}`);
  } catch (err) {
    lastError = err;
  }

  if (lastError instanceof SteamSdkError && lastError.code !== 'HTTP_ERROR') {
    throw new SteamSdkError(lastError.code, `Unable to fetch wishlist for ${steamIdStr}: ${lastError.message}. Make sure the wishlist/profile is public or provide a valid apiKey.`, { cause: lastError });
  }
  throw new SteamSdkError('UPSTREAM_ERROR', `Unable to fetch wishlist for ${steamIdStr} via Steam Web API and public endpoint. Make sure the profile wishlist is public or provide a valid apiKey.`, { cause: lastError });
}

/**
 * 获取 SteamLive 促销列表。
 * @param {object} [options] 支持 region, sort, page, size, minDiscount, maxPrice, q
 */
export async function getSteamLiveDeals(options = {}) {
  const opts = normalizeOptions(options);
  if (!opts.steamLiveBaseUrl) {
    throw new SteamSdkError('UPSTREAM_ERROR', 'steamLiveBaseUrl is required for getSteamLiveDeals');
  }
  const params = new URLSearchParams();
  params.set('region', options.region || 'cn');
  for (const key of ['sort', 'page', 'size', 'minDiscount', 'maxPrice', 'q']) {
    if (options[key] !== undefined && options[key] !== null) {
      params.set(key, String(options[key]));
    }
  }
  const data = await requestJson(`${opts.steamLiveBaseUrl}/api/deals?${params.toString()}`, opts);
  return {
    total: data?.total ?? 0,
    page: data?.page ?? Number(options.page || 1),
    size: data?.size ?? (options.size ? Number(options.size) : (Array.isArray(data?.items) ? data.items.length : 0)),
    items: Array.isArray(data?.items) ? data.items : [],
  };
}

/**
 * 获取 SteamLive 游戏详情（含跨区价格 prices）。
 * @param {number} appid
 * @param {object} [options]
 */
export async function getSteamLiveGame(appid, options = {}) {
  const id = validateAppId(appid);
  const opts = normalizeOptions(options);
  if (!opts.steamLiveBaseUrl) {
    throw new SteamSdkError('UPSTREAM_ERROR', 'steamLiveBaseUrl is required for getSteamLiveGame');
  }
  const data = await requestJson(`${opts.steamLiveBaseUrl}/api/game/${id}`, opts);
  if (!data || data.error || data.appid == null) {
    throw new SteamSdkError('NOT_FOUND', `SteamLive game not found: ${id}`, { status: 404 });
  }
  return {
    appid: data.appid ?? id,
    title: data.title ?? '',
    titleCn: data.titleCn ?? data.title ?? '',
    header: data.header ?? '',
    priceLocal: data.priceLocal ?? null,
    priceCny: data.priceCny ?? null,
    originalLocal: data.originalLocal ?? null,
    originalCny: data.originalCny ?? null,
    discount: data.discount ?? 0,
    lowestCny: data.lowestCny ?? null,
    lowestRegion: data.lowestRegion ?? null,
    low: data.low ?? null,
    isFree: Boolean(data.isFree),
    discountEnd: data.discountEnd ?? null,
    rating: data.rating ?? null,
    players: data.players ?? null,
    steamUrl: data.steamUrl ?? `https://store.steampowered.com/app/${id}/`,
    raw: data,
  };
}

/**
 * 搜索 SteamLive 游戏。
 * @param {string} query
 * @param {object} [options]
 */
export async function getSteamLiveSearch(query, options = {}) {
  if (typeof query !== 'string' || !query.trim()) {
    throw new SteamSdkError('INVALID_INPUT', 'getSteamLiveSearch requires a non-empty search query string');
  }
  const opts = normalizeOptions(options);
  if (!opts.steamLiveBaseUrl) {
    throw new SteamSdkError('UPSTREAM_ERROR', 'steamLiveBaseUrl is required for getSteamLiveSearch');
  }
  const q = query.trim();
  const params = new URLSearchParams({ q });
  if (options.limit !== undefined) params.set('limit', String(options.limit));
  const data = await requestJson(`${opts.steamLiveBaseUrl}/api/search?${params.toString()}`, opts);
  const items = Array.isArray(data) ? data : Array.isArray(data?.items) ? data.items : [];
  return { query: q, items };
}

/**
 * 获取 SteamLive 首页聚合数据（/api/home?region=）。
 * @param {object} [options]
 */
export async function getSteamLiveHome(options = {}) {
  const opts = normalizeOptions(options);
  if (!opts.steamLiveBaseUrl) {
    throw new SteamSdkError('UPSTREAM_ERROR', 'steamLiveBaseUrl is required for getSteamLiveHome');
  }
  const params = new URLSearchParams({ region: options.region || 'cn' });
  return requestJson(`${opts.steamLiveBaseUrl}/api/home?${params.toString()}`, opts);
}

/**
 * 创建绑定公共选项的 SDK 实例，内部复用顶层函数。
 * @param {object} [options]
 */
export function createSteamSdk(options = {}) {
  const base = options || {};
  const merge = (opts) => ({ ...base, ...(opts || {}) });
  const withSteamId = (steamIdOrOpts, opts, fn, firstArg) => {
    const resolved = resolveSteamIdArg(steamIdOrOpts, opts);
    return fn(firstArg, resolved.steamId ?? base.steamId, { ...base, ...resolved.options });
  };
  return {
    getAppDetails: (appid, opts) => getAppDetails(appid, merge(opts)),
    getPrice: (appid, opts) => getPrice(appid, merge(opts)),
    getPriceHistory: (appid, opts) => getPriceHistory(appid, merge(opts)),
    getPlayerCount: (appid, opts) => getPlayerCount(appid, merge(opts)),
    getAchievements: (appid, steamId, opts) => {
      const resolved = resolveSteamIdArg(steamId, opts);
      return getAchievements(appid, resolved.steamId ?? base.steamId, { ...base, ...resolved.options });
    },
    getGlobalAchievements: (appid, opts) => getGlobalAchievements(appid, merge(opts)),
    getOwnedGames: (steamId, opts) => {
      const resolved = resolveSteamIdArg(steamId, opts);
      return getOwnedGames(resolved.steamId ?? base.steamId, { ...base, ...resolved.options });
    },
    getWishlist: (steamId, opts) => {
      const resolved = resolveSteamIdArg(steamId, opts);
      return getWishlist(resolved.steamId ?? base.steamId, { ...base, ...resolved.options });
    },
    getSteamLiveDeals: (opts) => getSteamLiveDeals(merge(opts)),
    getSteamLiveGame: (appid, opts) => getSteamLiveGame(appid, merge(opts)),
    getSteamLiveSearch: (query, opts) => getSteamLiveSearch(query, merge(opts)),
    getSteamLiveHome: (opts) => getSteamLiveHome(merge(opts)),
  };
}
