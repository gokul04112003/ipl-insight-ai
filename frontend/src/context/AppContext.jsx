import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { predictionService } from '../services/predictionService';

const AppContext = createContext(null);

export function AppProvider({ children }) {
  const [selectedSeason, setSelectedSeason] = useState('ALL');
  const [dataStatus, setDataStatus] = useState(null);
  const [statusError, setStatusError] = useState(null);

  const refreshDataStatus = useCallback(async () => {
    try {
      const status = await predictionService.getDataStatus();
      setDataStatus(status);
      setStatusError(null);
    } catch (err) {
      setStatusError(err.message || 'Backend connection unavailable');
    }
  }, []);

  useEffect(() => {
    refreshDataStatus();
  }, [refreshDataStatus]);

  return (
    <AppContext.Provider
      value={{
        selectedSeason,
        setSelectedSeason,
        dataStatus,
        statusError,
        refreshDataStatus,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useAppContext must be used inside AppProvider');
  return ctx;
}
