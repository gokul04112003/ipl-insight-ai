import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { authService, clearAuthToken, getAuthToken } from '../services/authService';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(Boolean(getAuthToken()));
  const [authModalOpen, setAuthModalOpen] = useState(false);

  const refreshUser = useCallback(async () => {
    const token = getAuthToken();
    if (!token) {
      setUser(null);
      setAuthLoading(false);
      return null;
    }
    setAuthLoading(true);
    try {
      const me = await authService.getMe();
      setUser(me);
      return me;
    } catch {
      clearAuthToken();
      setUser(null);
      return null;
    } finally {
      setAuthLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const login = useCallback(async (username, password) => {
    const res = await authService.login(username, password);
    setUser(res.user);
    setAuthModalOpen(false);
    return res.user;
  }, []);

  const register = useCallback(async (username, password) => {
    const res = await authService.register(username, password);
    setUser(res.user);
    setAuthModalOpen(false);
    return res.user;
  }, []);

  const logout = useCallback(async () => {
    await authService.logout();
    setUser(null);
  }, []);

  const isAdmin = String(user?.role || '').trim().toLowerCase() === 'admin';

  return (
    <AuthContext.Provider
      value={{
        user,
        isAdmin,
        authLoading,
        authModalOpen,
        openAuthModal: () => setAuthModalOpen(true),
        closeAuthModal: () => setAuthModalOpen(false),
        login,
        register,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
