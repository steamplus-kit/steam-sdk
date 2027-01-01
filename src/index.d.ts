export type SteamSdkErrorCode =
  | 'INVALID_INPUT'
  | 'NOT_FOUND'
  | 'MISSING_API_KEY'
  | 'HTTP_ERROR'
  | 'TIMEOUT'
  | 'UPSTREAM_ERROR';

export declare class SteamSdkError extends Error {
  constructor(code: SteamSdkErrorCode | string, message: string, extra?: { status?: number; cause?: unknown });
  code: SteamSdkErrorCode | string;
  status: number | null;
}

export type FetchLike = (input: string | URL | Request, init?: RequestInit) => Promise<Response>;

export interface SteamSdkOptions {
  apiKey?: string;
  steamId?: string;
  cc?: string;
  lang?: string;
  steamLiveBaseUrl?: string;
  timeoutMs?: number;
  retries?: number;
  fetch?: FetchLike;
  region?: string;
  sort?: string;
  page?: number;
  size?: number;
  minDiscount?: number;
  maxPrice?: number;
  q?: string;
  limit?: number;
}

export interface AppDetails {
  appid: number;
  name: string;
  isFree: boolean;
  type: string;
  headerImage: string;
  shortDescription: string;
  developers: string[];
  publishers: string[];
  releaseDate: string | null;
  platforms: string[];
  source: 'steam';
}

export interface PriceResult {
  appid: number;
  cc: string;
  currency: string;
  initial: number | null;
  final: number | null;
  discountPercent: number;
  isFree: boolean;
  formattedFinal: string;
  formattedInitial: string;
  source: 'steam' | 'steamlive';
}

export interface PriceHistoryResult {
  appid: number;
  currency: 'CNY';
  currentPrice: number | null;
  originalPrice: number | null;
  discountPercent: number;
  lowestPrice: number | null;
  lowestRegion: string | null;
  lowestAt: number | null;
  isHistoricalLow: boolean;
  prices: Array<Record<string, unknown>>;
  source: 'steamlive';
}

export interface PlayerCountResult {
  appid: number;
  playerCount: number;
  fetchedAt: string;
}

export interface AchievementItem {
  name: string;
  percent?: number;
  displayName?: string;
  achieved?: boolean;
  unlockTime?: number | null;
  description?: string;
  icon?: string;
}

export interface AchievementsResult {
  appid: number;
  steamId: string | null;
  mode: 'player' | 'global';
  total: number;
  unlocked: number;
  percentage: number;
  achievements: AchievementItem[];
}

export interface GlobalAchievementsResult {
  appid: number;
  achievements: Array<{ name: string; percent: number }>;
}

export interface OwnedGamesResult {
  steamId: string;
  gameCount: number;
  games: Array<{
    appid: number;
    name: string;
    playtimeForever: number;
    playtime2Weeks: number;
    imgIconUrl: string;
  }>;
}

export interface WishlistResult {
  steamId: string;
  items: Array<{ appid: number; priority: number; dateAdded: number }>;
}

export interface SteamLiveDealsResult {
  total: number;
  page: number;
  size: number;
  items: Array<Record<string, unknown>>;
}

export interface SteamLiveGame {
  appid: number;
  title: string;
  titleCn: string;
  header: string;
  priceLocal: number | null;
  priceCny: number | null;
  originalLocal: number | null;
  originalCny: number | null;
  discount: number;
  lowestCny: number | null;
  lowestRegion: string | null;
  low: { cny?: number; region?: string; at?: number } | null;
  isFree: boolean;
  discountEnd: number | null;
  rating: number | null;
  players: number | null;
  steamUrl: string;
  raw: Record<string, unknown>;
}

export interface SteamLiveSearchResult {
  query: string;
  items: Array<Record<string, unknown>>;
}

export interface SteamSdk {
  getAppDetails(appid: number | string, options?: SteamSdkOptions): Promise<AppDetails>;
  getPrice(appid: number | string, options?: SteamSdkOptions): Promise<PriceResult>;
  getPriceHistory(appid: number | string, options?: SteamSdkOptions): Promise<PriceHistoryResult>;
  getPlayerCount(appid: number | string, options?: SteamSdkOptions): Promise<PlayerCountResult>;
  getAchievements(appid: number | string, steamId?: string | SteamSdkOptions, options?: SteamSdkOptions): Promise<AchievementsResult>;
  getGlobalAchievements(appid: number | string, options?: SteamSdkOptions): Promise<GlobalAchievementsResult>;
  getOwnedGames(steamId?: string | SteamSdkOptions, options?: SteamSdkOptions): Promise<OwnedGamesResult>;
  getWishlist(steamId?: string | SteamSdkOptions, options?: SteamSdkOptions): Promise<WishlistResult>;
  getSteamLiveDeals(options?: SteamSdkOptions): Promise<SteamLiveDealsResult>;
  getSteamLiveGame(appid: number | string, options?: SteamSdkOptions): Promise<SteamLiveGame>;
  getSteamLiveSearch(query: string, options?: SteamSdkOptions): Promise<SteamLiveSearchResult>;
  getSteamLiveHome(options?: SteamSdkOptions): Promise<Record<string, unknown>>;
}

export declare function getAppDetails(appid: number | string, options?: SteamSdkOptions): Promise<AppDetails>;
export declare function getPrice(appid: number | string, options?: SteamSdkOptions): Promise<PriceResult>;
export declare function getPriceHistory(appid: number | string, options?: SteamSdkOptions): Promise<PriceHistoryResult>;
export declare function getPlayerCount(appid: number | string, options?: SteamSdkOptions): Promise<PlayerCountResult>;
export declare function getAchievements(appid: number | string, steamId?: string | SteamSdkOptions, options?: SteamSdkOptions): Promise<AchievementsResult>;
export declare function getGlobalAchievements(appid: number | string, options?: SteamSdkOptions): Promise<GlobalAchievementsResult>;
export declare function getOwnedGames(steamId?: string | SteamSdkOptions, options?: SteamSdkOptions): Promise<OwnedGamesResult>;
export declare function getWishlist(steamId?: string | SteamSdkOptions, options?: SteamSdkOptions): Promise<WishlistResult>;
export declare function getSteamLiveDeals(options?: SteamSdkOptions): Promise<SteamLiveDealsResult>;
export declare function getSteamLiveGame(appid: number | string, options?: SteamSdkOptions): Promise<SteamLiveGame>;
export declare function getSteamLiveSearch(query: string, options?: SteamSdkOptions): Promise<SteamLiveSearchResult>;
export declare function getSteamLiveHome(options?: SteamSdkOptions): Promise<Record<string, unknown>>;
export declare function createSteamSdk(options?: SteamSdkOptions): SteamSdk;
