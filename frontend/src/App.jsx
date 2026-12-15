import { BrowserRouter, Route, Routes, useLocation } from 'react-router-dom';
import { AnimatePresence } from 'framer-motion';
import { AppProvider } from './context/AppContext';
import { AuthProvider } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import MainLayout from './components/layout/MainLayout';
import Dashboard from './pages/Dashboard';
import Players from './pages/Players';
import PlayerProfilePage from './pages/PlayerProfilePage';
import Prediction from './pages/Prediction';
import Teams from './pages/Teams';
import Comparison from './pages/Comparison';
import AuctionHub from './pages/AuctionHub';
import JoinAuctionRoom from './pages/JoinAuctionRoom';
import AuctionLobby from './pages/AuctionLobby';
import LiveAuctionArena from './pages/LiveAuctionArena';
import AuctionResults from './pages/AuctionResults';
import Analytics from './pages/Analytics';
import DataCenter from './pages/DataCenter';

const ROUTE_TITLES = [
  { path: '/', title: 'Command Center' },
  { path: '/players', title: 'Player Explorer' },
  { path: '/prediction', title: 'Franchise Fit' },
  { path: '/teams', title: 'Team Intelligence' },
  { path: '/comparison', title: 'Player Comparison' },
  { path: '/auction', title: 'Auction Arena' },
  { path: '/analytics', title: 'Performance Analytics' },
  { path: '/data-center', title: 'Data Center' },
];

function resolveTitle(pathname) {
  if (pathname.startsWith('/players/')) return 'Player Profile';
  if (pathname.startsWith('/auction/join/')) return 'Join Auction Room';
  if (pathname.includes('/lobby')) return 'Auction Waiting Lobby';
  if (pathname.includes('/live')) return 'Live Auction Arena';
  if (pathname.includes('/results')) return 'Auction Results';
  const match = ROUTE_TITLES.find((r) => r.path === pathname);
  return match ? match.title : 'IPL INSIGHT';
}

function AppRoutes() {
  const location = useLocation();
  const pageTitle = resolveTitle(location.pathname);

  return (
    <MainLayout pageTitle={pageTitle}>
      <AnimatePresence mode="wait">
        <Routes location={location} key={location.pathname}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/players" element={<Players />} />
          <Route path="/players/:playerId" element={<PlayerProfilePage />} />
          <Route path="/prediction" element={<Prediction />} />
          <Route path="/teams" element={<Teams />} />
          <Route path="/comparison" element={<Comparison />} />
          <Route path="/auction" element={<AuctionHub />} />
          <Route path="/auction/join/:inviteToken" element={<JoinAuctionRoom />} />
          <Route path="/auction/room/:roomId/lobby" element={<AuctionLobby />} />
          <Route path="/auction/room/:roomId/live" element={<LiveAuctionArena />} />
          <Route path="/auction/room/:roomId/results" element={<AuctionResults />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/data-center" element={<DataCenter />} />
        </Routes>
      </AnimatePresence>
    </MainLayout>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <AppProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </AppProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}
