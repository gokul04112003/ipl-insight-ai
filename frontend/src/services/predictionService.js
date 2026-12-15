import { httpClient } from './httpClient';

export const predictionService = {
  predictPlayer: (payload) => httpClient.post('/predictions/predict', payload),
  getHistory: (limit = 15) => httpClient.get(`/predictions/history?limit=${limit}`),
  getTeams: () => httpClient.get('/teams'),
  getTeamDetail: (teamCode) => httpClient.get(`/teams/${encodeURIComponent(teamCode)}`),
  getAnalyticsOverview: (season) =>
    httpClient.get(`/analytics/overview${season ? `?season=${encodeURIComponent(season)}` : ''}`),
  getSeasonTrends: () => httpClient.get('/analytics/seasons'),
  getVenueMatrix: () => httpClient.get('/analytics/venues'),
  simulateAuction: (payload) => httpClient.post('/auction/simulate', payload),
  getAuctionPool: () => httpClient.get('/auction/pool'),
  getPlayerRankings: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, String(v));
    });
    return httpClient.get(`/players/rankings?${qs.toString()}`);
  },
  getPlayerCategories: () => httpClient.get('/players/categories'),
  getDataStatus: () => httpClient.get('/data/status'),
  getSyncStatus: () => httpClient.get('/data/sync-status'),
  getNeonServicesStatus: () => httpClient.get('/data/neon-services'),
  getAiGatewayModels: () => httpClient.get('/predictions/ai-gateway/models'),
  getAiScoutingBrief: (playerId, model = null) =>
    httpClient.post('/predictions/ai-gateway/scouting-brief', {
      player_id: playerId,
      ...(model ? { model } : {}),
    }),
  triggerSync: (payload = {}) => httpClient.post('/data/sync', payload),
};
