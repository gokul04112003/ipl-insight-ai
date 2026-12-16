import { httpClient } from './httpClient';

export const playerService = {
  listPlayers: (params = {}) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set('search', params.search);
    if (params.role && params.role !== 'ALL') qs.set('role', params.role);
    if (params.team && params.team !== 'ALL') qs.set('team', params.team);
    if (params.sort_by) qs.set('sort_by', params.sort_by);
    if (params.limit) qs.set('limit', String(params.limit));
    if (params.offset) qs.set('offset', String(params.offset));
    const query = qs.toString();
    return httpClient.get(`/players${query ? `?${query}` : ''}`);
  },

  getPlayer: (playerId) => httpClient.get(`/players/${encodeURIComponent(playerId)}`),

  getPlayerComparison: (playerAId, playerBId) =>
    httpClient.get(
      `/players/compare?player_a=${encodeURIComponent(playerAId)}&player_b=${encodeURIComponent(playerBId)}`
    ),

  createPlayer: (payload) => httpClient.post('/players', payload),

  updatePlayer: (playerId, payload) =>
    httpClient.patch(`/players/${encodeURIComponent(playerId)}`, payload),

  deletePlayer: (playerId) =>
    httpClient.delete(`/players/${encodeURIComponent(playerId)}`),
};
