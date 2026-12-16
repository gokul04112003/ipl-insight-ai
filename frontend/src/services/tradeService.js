import { httpClient } from './httpClient';

export const tradeService = {
  listTrades: (params = {}) => {
    const qs = new URLSearchParams();
    if (params.player_id) qs.set('player_id', params.player_id);
    if (params.team && params.team !== 'ALL') qs.set('team', params.team);
    if (params.status && params.status !== 'ALL') qs.set('status', params.status);
    if (params.tx_type && params.tx_type !== 'ALL') qs.set('tx_type', params.tx_type);
    if (params.limit) qs.set('limit', String(params.limit));
    const query = qs.toString();
    return httpClient.get(`/trades${query ? `?${query}` : ''}`);
  },
  createTrade: (payload) => httpClient.post('/trades', payload),
  registerMissingPlayer: (payload) => httpClient.post('/trades/players', payload),
  correctTrade: (txId, payload) => httpClient.patch(`/trades/${txId}/correct`, payload),
  syncTrades: () => httpClient.post('/trades/sync', {}),
  syncCurrentIpl: () => httpClient.post('/trades/sync-current-ipl', {}),
};
