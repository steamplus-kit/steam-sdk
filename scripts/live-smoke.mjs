import assert from 'node:assert/strict';
import {
  getAppDetails,
  getPrice,
  getPriceHistory,
  getPlayerCount,
  getAchievements,
  getGlobalAchievements,
  getSteamLiveDeals,
  getSteamLiveGame,
  getSteamLiveSearch,
  getSteamLiveHome,
} from '../src/index.js';

const steamLiveBaseUrl = process.env.STEAMLIVE_LOCAL_URL || 'http://127.0.0.1:19001/steamlive';
const publicLiveUrl = process.env.STEAMLIVE_PUBLIC_URL || 'https://hub.leansoftx.com/steamlive';

const results = [];

const appDetails = await getAppDetails(550);
assert.equal(appDetails.appid, 550);
results.push(`getAppDetails(550) -> ${appDetails.name}`);

const price = await getPrice(550);
assert.equal(price.final, 7);
results.push(`getPrice(550) -> ¥${price.final}`);

const freePrice = await getPrice(730);
assert.equal(freePrice.isFree, true);
results.push(`getPrice(730) -> isFree=${freePrice.isFree}`);

const history = await getPriceHistory(550, { steamLiveBaseUrl });
assert.equal(history.currency, 'CNY');
results.push(`getPriceHistory(550) -> current=${history.currentPrice} low=${history.lowestPrice}`);

const players = await getPlayerCount(730);
assert.ok(players.playerCount > 0);
results.push(`getPlayerCount(730) -> ${players.playerCount}`);

const globalAch = await getGlobalAchievements(730);
assert.ok(globalAch.achievements.length > 0);
results.push(`getGlobalAchievements(730) -> ${globalAch.achievements.length} items`);

const ach = await getAchievements(730);
assert.equal(ach.mode, 'global');
results.push(`getAchievements(730) without key -> mode=${ach.mode}, total=${ach.total}`);

const deals = await getSteamLiveDeals({ steamLiveBaseUrl, region: 'cn', size: 3 });
assert.ok(deals.items.length > 0);
results.push(`getSteamLiveDeals -> total=${deals.total}`);

const liveGame = await getSteamLiveGame(550, { steamLiveBaseUrl });
assert.equal(liveGame.appid, 550);
results.push(`getSteamLiveGame(550) -> ${liveGame.titleCn}`);

const search = await getSteamLiveSearch('left', { steamLiveBaseUrl });
assert.ok(search.items.length > 0);
results.push(`getSteamLiveSearch('left') -> ${search.items.length} items`);

const home = await getSteamLiveHome({ steamLiveBaseUrl, region: 'cn' });
assert.ok(home && typeof home === 'object');
results.push(`getSteamLiveHome -> ok`);

const pubHome = await getSteamLiveHome({ steamLiveBaseUrl: publicLiveUrl, region: 'cn' });
assert.ok(pubHome && typeof pubHome === 'object');
results.push(`getSteamLiveHome(public) -> ok`);

console.log(results.join('\n'));
console.log('Live smoke tests passed.');
