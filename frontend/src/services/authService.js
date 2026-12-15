import { API_BASE } from './httpClient';

const AUTH_TOKEN_KEY = 'ipl_auth_token';

export function getAuthToken() {
  try {
    return localStorage.getItem(AUTH_TOKEN_KEY) || '';
  } catch {
    return '';
  }
}

export function setAuthToken(token) {
  try {
    if (token) {
      localStorage.setItem(AUTH_TOKEN_KEY, token);
    } else {
      localStorage.removeItem(AUTH_TOKEN_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

export function clearAuthToken() {
  setAuthToken('');
}

async function authRequest(path, options = {}) {
  const token = getAuthToken();
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Authentication request failed (${res.status})`);
  }
  return data;
}

export const authService = {
  register: async (username, password) => {
    const res = await authRequest('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
    if (res.access_token) setAuthToken(res.access_token);
    return res;
  },
  login: async (username, password) => {
    const res = await authRequest('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
    if (res.access_token) setAuthToken(res.access_token);
    return res;
  },
  getMe: () => authRequest('/auth/me', { method: 'GET' }),
  neonStatus: () => authRequest('/auth/neon/status', { method: 'GET' }),
  neonRegister: async (email, password, name = null) => {
    const res = await authRequest('/auth/neon/register', {
      method: 'POST',
      body: JSON.stringify({ email, password, ...(name ? { name } : {}) }),
    });
    if (res.access_token) setAuthToken(res.access_token);
    return res;
  },
  neonLogin: async (email, password) => {
    const res = await authRequest('/auth/neon/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    if (res.access_token) setAuthToken(res.access_token);
    return res;
  },
  logout: async () => {
    try {
      await authRequest('/auth/logout', { method: 'POST' });
    } finally {
      clearAuthToken();
    }
  },
};
