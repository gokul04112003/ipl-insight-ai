import { API_BASE, httpClient } from './httpClient';

const SESSION_PREFIX = 'ipl_auction_session_';

export function saveRoomSession(roomId, sessionToken, participantId, inviteToken = undefined) {
  if (!roomId) return;
  try {
    const existing = getRoomSession(roomId) || {};
    const next = {
      sessionToken: sessionToken ?? existing.sessionToken ?? null,
      participantId: participantId ?? existing.participantId ?? null,
      inviteToken: inviteToken !== undefined ? inviteToken : existing.inviteToken ?? null,
    };
    localStorage.setItem(`${SESSION_PREFIX}${roomId}`, JSON.stringify(next));
  } catch {
    // ignore storage errors
  }
}

export function getRoomSession(roomId) {
  if (!roomId) return null;
  try {
    const raw = localStorage.getItem(`${SESSION_PREFIX}${roomId}`);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function clearRoomSession(roomId) {
  if (!roomId) return;
  try {
    localStorage.removeItem(`${SESSION_PREFIX}${roomId}`);
  } catch {
    // ignore storage errors
  }
}

export function pruneStaleRoomSessions(activeRoomIds) {
  if (!Array.isArray(activeRoomIds)) return 0;
  const activeSet = new Set(activeRoomIds);
  let removed = 0;
  try {
    const keysToDelete = [];
    for (let i = 0; i < localStorage.length; i += 1) {
      const k = localStorage.key(i);
      if (k && k.startsWith(SESSION_PREFIX)) {
        const rid = k.slice(SESSION_PREFIX.length);
        if (!activeSet.has(rid)) keysToDelete.push(k);
      }
    }
    keysToDelete.forEach((k) => localStorage.removeItem(k));
    removed = keysToDelete.length;
  } catch {
    // ignore storage errors
  }
  return removed;
}

function authHeaders(roomId) {
  const session = getRoomSession(roomId);
  return session?.sessionToken ? { 'X-Auction-Token': session.sessionToken } : {};
}

async function authFetch(path, options = {}, roomId) {
  let bearer = '';
  try {
    bearer = localStorage.getItem('ipl_auth_token') || '';
  } catch {
    bearer = '';
  }
  const { timeoutMs = 12000, headers: extraHeaders, ...fetchOptions } = options;
  const controller = new AbortController();
  const timerId = timeoutMs > 0 ? setTimeout(() => controller.abort(), timeoutMs) : null;
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      ...fetchOptions,
      signal: fetchOptions.signal || controller.signal,
      headers: {
        'Content-Type': 'application/json',
        ...(bearer ? { Authorization: `Bearer ${bearer}` } : {}),
        ...authHeaders(roomId),
        ...(extraHeaders || {}),
      },
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.detail || `Request failed (${res.status})`);
      err.status = res.status;
      throw err;
    }
    return data;
  } catch (err) {
    if (err?.name === 'AbortError') {
      const timeoutErr = new Error('Request timed out. Please try again.');
      timeoutErr.status = 408;
      timeoutErr.isTimeout = true;
      throw timeoutErr;
    }
    throw err;
  } finally {
    if (timerId) clearTimeout(timerId);
  }
}

function resolveWebSocketOrigin() {
  const explicitWs = (import.meta.env.VITE_WS_URL || '').trim().replace(/\/+$/, '');
  if (explicitWs) {
    return explicitWs.endsWith('/ws') ? explicitWs.slice(0, -3) : explicitWs;
  }
  const rawApi = (import.meta.env.VITE_API_URL || import.meta.env.VITE_API_BASE_URL || '').trim();
  if (/^https?:\/\//i.test(rawApi)) {
    try {
      const parsed = new URL(rawApi);
      const wsProto = parsed.protocol === 'https:' ? 'wss:' : 'ws:';
      return `${wsProto}//${parsed.host}`;
    } catch {
      // fall back to window.location
    }
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}`;
}

export function buildAuctionWebSocketUrl(roomId) {
  const session = getRoomSession(roomId);
  const wsOrigin = resolveWebSocketOrigin();
  const base = `${wsOrigin}/ws/auction/${encodeURIComponent(roomId)}`;
  return session?.sessionToken
    ? `${base}?token=${encodeURIComponent(session.sessionToken)}`
    : base;
}

export const auctionService = {
  listRooms: () => httpClient.get('/auction/rooms'),
  createRoom: (payload) => httpClient.post('/auction/rooms', payload),
  previewInvite: (token) => httpClient.get(`/auction/invite/${encodeURIComponent(token)}`),
  joinInvite: (token, payload) =>
    httpClient.post(`/auction/invite/${encodeURIComponent(token)}/join`, payload),

  getRoomState: (roomId) => authFetch(`/auction/rooms/${encodeURIComponent(roomId)}`, { method: 'GET' }, roomId),
  restoreSession: (roomId) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/session`, { method: 'POST' }, roomId),
  ensureRoomSession: async (roomId) => {
    if (!roomId) return null;
    try {
      const res = await authFetch(
        `/auction/rooms/${encodeURIComponent(roomId)}/session`,
        { method: 'POST' },
        roomId
      );
      if (res?.session_token || res?.participant_id) {
        saveRoomSession(roomId, res.session_token || null, res.participant_id || null);
      }
      return res;
    } catch (err) {
      // If a stale room token was cached, clear it and retry once with user Bearer auth
      if (getRoomSession(roomId)?.sessionToken) {
        clearRoomSession(roomId);
        let hasBearer = false;
        try {
          hasBearer = Boolean(localStorage.getItem('ipl_auth_token'));
        } catch {
          hasBearer = false;
        }
        if (hasBearer) {
          const retry = await authFetch(
            `/auction/rooms/${encodeURIComponent(roomId)}/session`,
            { method: 'POST' },
            roomId
          );
          if (retry?.session_token || retry?.participant_id) {
            saveRoomSession(roomId, retry.session_token || null, retry.participant_id || null);
          }
          return retry;
        }
      }
      throw err;
    }
  },
  selectTeam: (roomId, teamCode) =>
    authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}/select-team`,
      { method: 'POST', body: JSON.stringify({ team_code: teamCode }) },
      roomId
    ),
  toggleReady: (roomId, isReady) =>
    authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}/ready`,
      { method: 'POST', body: JSON.stringify({ is_ready: isReady }) },
      roomId
    ),
  hostAssignTeam: (roomId, participantId, teamCode) =>
    authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}/host/assign-team`,
      { method: 'POST', body: JSON.stringify({ participant_id: participantId, team_code: teamCode }) },
      roomId
    ),
  removeParticipant: (roomId, participantId) =>
    authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}/participants/${encodeURIComponent(participantId)}`,
      { method: 'DELETE' },
      roomId
    ),
  revokeInvite: (roomId, regenerate = false) =>
    authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}/invite/revoke?regenerate=${regenerate}`,
      { method: 'POST' },
      roomId
    ),
  openArena: (roomId) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/open-arena`, { method: 'POST' }, roomId),
  startAuction: (roomId) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/start`, { method: 'POST' }, roomId),
  pauseAuction: (roomId) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/pause`, { method: 'POST' }, roomId),
  resumeAuction: (roomId) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/resume`, { method: 'POST' }, roomId),
  endAuction: (roomId) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/end`, { method: 'POST' }, roomId),
  resetAuction: (roomId) =>
    authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}/reset`,
      { method: 'POST', body: JSON.stringify({ confirm: true }) },
      roomId
    ),
  updateAiSettings: (roomId, settings) =>
    authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}/ai-settings`,
      { method: 'PATCH', body: JSON.stringify(settings) },
      roomId
    ),
  updateRoomMode: (roomId, payload) =>
    authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}/mode`,
      { method: 'PATCH', body: JSON.stringify(payload) },
      roomId
    ),
  placeBid: (roomId, teamCode, bidAmountCr = null, options = {}) => {
    const idempotencyKey =
      options.idempotencyKey ||
      (typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `bid-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`);
    return authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}/bids`,
      {
        method: 'POST',
        timeoutMs: options.timeoutMs ?? 10000,
        body: JSON.stringify({
          team_code: teamCode,
          ...(bidAmountCr !== null && bidAmountCr !== undefined ? { bid_amount_cr: bidAmountCr } : {}),
          idempotency_key: idempotencyKey,
          ...(options.expectedSequence !== undefined
            ? { expected_sequence: options.expectedSequence }
            : {}),
        }),
      },
      roomId
    );
  },
  finalizePlayer: (roomId) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/finalize`, { method: 'POST' }, roomId),
  markUnsold: (roomId) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/mark-unsold`, { method: 'POST' }, roomId),
  getResults: (roomId) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/results`, { method: 'GET' }, roomId),
  getCategories: () => httpClient.get('/auction/categories'),
  updateRoomCategories: (roomId, payload) =>
    authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}/categories`,
      { method: 'POST', body: JSON.stringify(payload) },
      roomId
    ),
  generateAuctionSets: (payload) =>
    authFetch(
      '/auction/sets/generate',
      { method: 'POST', body: JSON.stringify(payload) },
      payload?.room_id
    ),
  listAuctionSets: (roomId) =>
    httpClient.get(`/auction/sets${roomId ? `?room_id=${encodeURIComponent(roomId)}` : ''}`),
  getAuctionSet: (setId) => httpClient.get(`/auction/sets/${encodeURIComponent(setId)}`),
  confirmAuctionSet: (setId, payload, roomId = null) =>
    authFetch(
      `/auction/sets/${encodeURIComponent(setId)}/confirm`,
      { method: 'POST', body: JSON.stringify(payload || {}) },
      roomId
    ),
  getRoomQueue: (roomId) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/queue`, { method: 'GET' }, roomId),
  advanceQueueNext: (roomId) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/queue/next`, { method: 'POST' }, roomId),
  resetRoomQueue: (roomId) =>
    authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}/queue/reset`,
      { method: 'POST', body: JSON.stringify({ confirm: true }) },
      roomId
    ),
  startUnsoldRound: (roomId) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/unsold-round`, { method: 'POST' }, roomId),
  getRecommendations: (roomId, teamCode = null, limit = 5) => {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (teamCode) qs.set('team_code', teamCode);
    return httpClient.get(`/auction/rooms/${encodeURIComponent(roomId)}/recommendations?${qs.toString()}`);
  },
  getChatMessages: (roomId, limit = 120) =>
    authFetch(`/auction/rooms/${encodeURIComponent(roomId)}/chat?limit=${limit}`, { method: 'GET' }, roomId),
  sendChatMessage: (roomId, { message, messageType = 'user', clientMsgId = null }) =>
    authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}/chat`,
      {
        method: 'POST',
        body: JSON.stringify({
          message,
          message_type: messageType,
          ...(clientMsgId ? { client_msg_id: clientMsgId } : {}),
        }),
      },
      roomId
    ),
  deleteRoom: (roomId) =>
    authFetch(
      `/auction/rooms/${encodeURIComponent(roomId)}`,
      { method: 'DELETE' },
      roomId
    ),
};
