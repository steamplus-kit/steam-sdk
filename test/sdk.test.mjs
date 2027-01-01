import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  SteamSdkError,
  createSteamSdk,
  getAppDetails,
  getPrice,
  getPriceHistory,
  getPlayerCount,
  getAchievements,
  getGlobalAchievements,
  getOwnedGames,
  getWishlist,
  getSteamLiveDeals,
  getSteamLiveGame,
  getSteamLiveSearch,
  getSteamLiveHome,
} from '../src/index.js';

function jsonResponse(body, status = 200, headers = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json', ...headers },
  });
}

function mockFetch(handler) {
  const calls = [];
  const fn = async (url, init = {}) => {
    const u = String(url);
    calls.push({ url: u, init });
    return handler(u, init, calls.length);
  };
  fn.calls = calls;
  return fn;
}

const BASE_OPTS = {
  steamLiveBaseUrl: 'http://steamlive.local/steamlive',
  retries: 2,
};

// 1. getAppDetails
test('getAppDetails returns normalized details and throws NOT_FOUND on success:false', async () => {
  const fetchMock = mockFetch((url) => {
    if (url.includes('appids=550')) {
      return jsonResponse({
        550: {
          success: true,
          data: {
            type: 'game',
            name: 'Left 4 Dead 2',
            is_free: false,
            header_image: 'https://img',
            short_description: 'desc',
            developers: ['Valve'],
            publishers: ['Valve'],
            release_date: { coming_soon: false, date: '2009 年 11 月 17 日' },
            platforms: { windows: true, mac: true, linux: false },
          },
        },
      });
    }
    return jsonResponse({ 999999: { success: false } });
  });
  const opts = { ...BASE_OPTS, fetch: fetchMock };
  const details = await getAppDetails(550, opts);
  assert.equal(details.name, 'Left 4 Dead 2');
  assert.deepEqual(details.platforms, ['windows', 'mac']);
  assert.equal(details.releaseDate, '2009 年 11 月 17 日');
  assert.equal(details.source, 'steam');
  assert.ok(fetchMock.calls[0].init.headers['User-Agent'].startsWith('steam-sdk/0.1'));

  await assert.rejects(() => getAppDetails(999999, opts), (err) => {
    assert.ok(err instanceof SteamSdkError);
    assert.equal(err.code, 'NOT_FOUND');
    return true;
  });
});

test('all appid-taking methods reject invalid appids with INVALID_INPUT', async () => {
  const calls = [];
  const fn = mockFetch(() => calls.push(1));
  for (const method of [getAppDetails, getPrice, getPriceHistory, getPlayerCount, getAchievements, getGlobalAchievements, getSteamLiveGame]) {
    await assert.rejects(() => method(0, { ...BASE_OPTS, fetch: fn }), (e) => e.code === 'INVALID_INPUT');
    await assert.rejects(() => method('abc', { ...BASE_OPTS, fetch: fn }), (e) => e.code === 'INVALID_INPUT');
  }
  assert.equal(calls.length, 0);
});

// 2. getPrice
test('getPrice converts cents to major units and handles free games', async () => {
  const fetchMock = mockFetch(() =>
    jsonResponse({
      550: {
        success: true,
        data: {
          is_free: false,
          price_overview: {
            currency: 'CNY',
            initial: 3500,
            final: 700,
            discount_percent: 80,
            initial_formatted: '¥ 35.00',
            final_formatted: '¥ 7.00',
          },
        },
      },
      730: { success: true, data: { is_free: true } },
    }),
  );
  const paid = await getPrice(550, { ...BASE_OPTS, fetch: fetchMock });
  assert.equal(paid.final, 7);
  assert.equal(paid.initial, 35);
  assert.equal(paid.discountPercent, 80);
  assert.equal(paid.isFree, false);
  assert.equal(paid.source, 'steam');

  const free = await getPrice(730, { ...BASE_OPTS, fetch: fetchMock });
  assert.equal(free.isFree, true);
  assert.equal(free.final, 0);
  assert.equal(free.initial, 0);
  assert.equal(free.discountPercent, 0);
});

test('getPrice falls back to steamlive when Steam returns success:false', async () => {
  const fetchMock = mockFetch((url) => {
    if (url.includes('store.steampowered.com')) return jsonResponse({ 550: { success: false } });
    if (url.includes('/api/game/550')) {
      return jsonResponse({ appid: 550, isFree: false, priceCny: 7, originalCny: 35, discount: 80 });
    }
    return jsonResponse({}, 500);
  });
  const price = await getPrice(550, { ...BASE_OPTS, fetch: fetchMock });
  assert.equal(price.source, 'steamlive');
  assert.equal(price.final, 7);
  assert.equal(price.initial, 35);
});

// 3. getPriceHistory
test('getPriceHistory maps steamlive CNY fields and isHistoricalLow', async () => {
  const fetchMock = mockFetch(() =>
    jsonResponse({
      appid: 550,
      priceLocal: 7,
      priceCny: 6.73,
      originalLocal: 35,
      discount: 80,
      lowestCny: 6.73,
      lowestRegion: 'id',
      low: { cny: 6.73, region: 'id', at: 1798655415082 },
      prices: [{ region: 'id', priceCny: 6.73 }],
    }),
  );
  const hist = await getPriceHistory(550, { ...BASE_OPTS, fetch: fetchMock });
  assert.equal(hist.currency, 'CNY');
  assert.equal(hist.currentPrice, 6.73);
  assert.equal(hist.originalPrice, 35);
  assert.equal(hist.lowestPrice, 6.73);
  assert.equal(hist.lowestAt, 1798655415082);
  assert.equal(hist.isHistoricalLow, true);
  assert.equal(hist.prices.length, 1);
  assert.equal(hist.source, 'steamlive');
});

// 4. getPlayerCount
test('getPlayerCount reads response.player_count without API key', async () => {
  const fetchMock = mockFetch(() => jsonResponse({ response: { player_count: 1153152, result: 1 } }));
  const res = await getPlayerCount(730, { fetch: fetchMock, apiKey: '' });
  assert.equal(res.playerCount, 1153152);
  assert.equal(typeof res.fetchedAt, 'string');
});

// 5 & 6. achievements
test('getAchievements uses player mode with key+steamId and falls back to global without key', async () => {
  const fetchMock = mockFetch((url) => {
    if (url.includes('GetPlayerAchievements')) {
      return jsonResponse({
        playerstats: {
          success: true,
          achievements: [
            { apiname: 'ACH_1', name: 'First', achieved: 1, unlocktime: 123 },
            { apiname: 'ACH_2', name: 'Second', achieved: 0 },
          ],
        },
      });
    }
    if (url.includes('GetGlobalAchievementPercentagesForApp')) {
      return jsonResponse({ achievementpercentages: { achievements: [{ name: 'ACH_1', percent: '41.7' }] } });
    }
    return jsonResponse({}, 404);
  });

  const player = await getAchievements(730, '76561198000000000', { ...BASE_OPTS, apiKey: 'secret', fetch: fetchMock });
  assert.equal(player.mode, 'player');
  assert.equal(player.total, 2);
  assert.equal(player.unlocked, 1);
  assert.equal(player.percentage, 50);

  const global = await getAchievements(730, undefined, { ...BASE_OPTS, apiKey: undefined, steamId: undefined, fetch: fetchMock });
  assert.equal(global.mode, 'global');
  assert.equal(global.achievements[0].percent, 41.7);

  const ga = await getGlobalAchievements(730, { ...BASE_OPTS, fetch: fetchMock });
  assert.deepEqual(ga.achievements, [{ name: 'ACH_1', percent: 41.7 }]);
});

// 7. getOwnedGames
test('getOwnedGames throws MISSING_API_KEY without key and maps games with key', async () => {
  await assert.rejects(() => getOwnedGames('76561198000000000', { fetch: mockFetch(() => jsonResponse({})), apiKey: '' }), (e) => e.code === 'MISSING_API_KEY');

  const fetchMock = mockFetch((url) => {
    assert.ok(url.includes('include_appinfo=1'));
    assert.ok(url.includes('include_played_free_games=1'));
    return jsonResponse({
      response: {
        game_count: 1,
        games: [{ appid: 550, name: 'L4D2', playtime_forever: 600, playtime_2weeks: 30, img_icon_url: 'abc' }],
      },
    });
  });
  const owned = await getOwnedGames('76561198000000000', { fetch: fetchMock, apiKey: 'k' });
  assert.equal(owned.gameCount, 1);
  assert.deepEqual(owned.games[0], { appid: 550, name: 'L4D2', playtimeForever: 600, playtime2Weeks: 30, imgIconUrl: 'abc' });
});

// 8. getWishlist
test('getWishlist supports GetWishlist, public keyed-by-appid object and array formats', async () => {
  const steamId = '76561198000000000';
  const apiFetch = mockFetch(() => jsonResponse({ response: { items: [{ appid: 550, priority: 1, date_added: 100 }] } }));
  const viaApi = await getWishlist(steamId, { fetch: apiFetch, apiKey: 'k' });
  assert.deepEqual(viaApi.items, [{ appid: 550, priority: 1, dateAdded: 100 }]);

  const objFetch = mockFetch((url) => {
    assert.ok(url.includes('/wishlist/profiles/'));
    return jsonResponse({ 550: { priority: 2, date_added: 200 } });
  });
  const viaObj = await getWishlist(steamId, { fetch: objFetch, apiKey: '' });
  assert.deepEqual(viaObj.items, [{ appid: 550, priority: 2, dateAdded: 200 }]);

  const arrFetch = mockFetch(() => jsonResponse([{ appid: 730, priority: 3, date_added: 300 }]));
  const viaArr = await getWishlist(steamId, { fetch: arrFetch, apiKey: '' });
  assert.deepEqual(viaArr.items, [{ appid: 730, priority: 3, dateAdded: 300 }]);

  const failFetch = mockFetch(() => new Response('<html>login</html>', { status: 200 }));
  await assert.rejects(() => getWishlist(steamId, { fetch: failFetch, apiKey: '' }), (e) => e instanceof SteamSdkError);
});

// 9-12. SteamLive endpoints
test('getSteamLiveDeals, getSteamLiveGame, getSteamLiveSearch, getSteamLiveHome', async () => {
  const fetchMock = mockFetch((url) => {
    if (url.includes('/api/deals?')) {
      assert.ok(url.includes('region=cn'));
      assert.ok(url.includes('minDiscount=50'));
      return jsonResponse({ total: 100, page: 1, size: 2, items: [{ appid: 550 }] });
    }
    if (url.includes('/api/game/550')) {
      return jsonResponse({ appid: 550, title: 'L4D2', titleCn: '求生之路2', priceLocal: 7, priceCny: 7, originalLocal: 35, originalCny: 35, discount: 80, lowestCny: 6.73, lowestRegion: 'id', isFree: false, rating: 97, players: 1000 });
    }
    if (url.includes('/api/search?')) {
      return jsonResponse({ q: 'left', items: [{ appid: 550, name: 'Left 4 Dead 2' }] });
    }
    if (url.includes('/api/home?')) {
      return jsonResponse({ region: 'cn', featured: [] });
    }
    return jsonResponse({}, 404);
  });
  const opts = { ...BASE_OPTS, fetch: fetchMock };
  const deals = await getSteamLiveDeals({ ...opts, region: 'cn', minDiscount: 50, size: 2 });
  assert.equal(deals.total, 100);
  assert.equal(deals.items.length, 1);

  const game = await getSteamLiveGame(550, opts);
  assert.equal(game.titleCn, '求生之路2');
  assert.equal(game.priceCny, 7);
  assert.equal(game.raw.appid, 550);

  await assert.rejects(() => getSteamLiveGame(99999999, { ...opts, fetch: mockFetch(() => jsonResponse({ error: 'not_found', appid: 99999999 })) }), (e) => e.code === 'NOT_FOUND');

  const search = await getSteamLiveSearch('left', opts);
  assert.equal(search.query, 'left');
  assert.equal(search.items[0].appid, 550);
  await assert.rejects(() => getSteamLiveSearch('', opts), (e) => e.code === 'INVALID_INPUT');

  const home = await getSteamLiveHome(opts);
  assert.equal(home.region, 'cn');
});

// HTTP retry / timeout / error semantics
test('retries on HTTP 500 and succeeds; throws HTTP_ERROR with status when retries exhausted', async () => {
  let count = 0;
  const flakyFetch = mockFetch(() => {
    count += 1;
    if (count < 3) return jsonResponse({ err: 'boom' }, 500);
    return jsonResponse({ response: { player_count: 42 } });
  });
  const ok = await getPlayerCount(730, { fetch: flakyFetch, retries: 2 });
  assert.equal(ok.playerCount, 42);
  assert.equal(count, 3);

  let alwaysCount = 0;
  const always500 = mockFetch(() => {
    alwaysCount += 1;
    return jsonResponse({ err: 'down' }, 500, { 'retry-after': '10' });
  });
  const started = Date.now();
  await assert.rejects(() => getPlayerCount(730, { fetch: always500, retries: 1 }), (err) => {
    assert.equal(err.code, 'HTTP_ERROR');
    assert.equal(err.status, 500);
    return true;
  });
  assert.equal(alwaysCount, 2);
  assert.ok(Date.now() - started < 4000, 'Retry-After capped at 3s');
});

test('timeout produces SteamSdkError code TIMEOUT', async () => {
  const hangingFetch = (_url, init) =>
    new Promise((_resolve, reject) => {
      init.signal.addEventListener('abort', () => {
        const e = new Error('aborted');
        e.name = 'AbortError';
        reject(e);
      });
    });
  await assert.rejects(() => getPlayerCount(730, { fetch: hangingFetch, timeoutMs: 20, retries: 0 }), (err) => {
    assert.equal(err.code, 'TIMEOUT');
    assert.ok(err instanceof SteamSdkError);
    return true;
  });
});

test('createSteamSdk binds common options and steamId', async () => {
  const fetchMock = mockFetch((url) => {
    if (url.includes('GetOwnedGames')) {
      assert.ok(url.includes('steamid=76561198000000000'));
      assert.ok(url.includes('key=bound-key'));
      return jsonResponse({ response: { games: [] } });
    }
    if (url.includes('appdetails')) {
      return jsonResponse({ 730: { success: true, data: { is_free: true, name: 'CS2' } } });
    }
    return jsonResponse({}, 404);
  });
  const sdk = createSteamSdk({ fetch: fetchMock, apiKey: 'bound-key', steamId: '76561198000000000' });
  assert.equal(typeof sdk.getAppDetails, 'function');
  assert.equal(typeof sdk.getPrice, 'function');
  assert.equal(typeof sdk.getPriceHistory, 'function');
  assert.equal(typeof sdk.getPlayerCount, 'function');
  assert.equal(typeof sdk.getAchievements, 'function');
  assert.equal(typeof sdk.getGlobalAchievements, 'function');
  assert.equal(typeof sdk.getOwnedGames, 'function');
  assert.equal(typeof sdk.getWishlist, 'function');
  assert.equal(typeof sdk.getSteamLiveDeals, 'function');
  assert.equal(typeof sdk.getSteamLiveGame, 'function');
  assert.equal(typeof sdk.getSteamLiveSearch, 'function');
  assert.equal(typeof sdk.getSteamLiveHome, 'function');
  const price = await sdk.getPrice(730);
  assert.equal(price.isFree, true);
  const owned = await sdk.getOwnedGames();
  assert.equal(owned.gameCount, 0);
});
