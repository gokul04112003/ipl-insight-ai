import { useParams } from 'react-router-dom';
import PlayerProfile from '../components/players/PlayerProfile';
import ErrorBanner from '../components/common/ErrorBanner';
import LoadingPanel from '../components/common/LoadingPanel';
import { useAsyncData } from '../hooks/useAsyncData';
import { playerService } from '../services/playerService';

export default function PlayerProfilePage() {
  const { playerId } = useParams();
  const { data, loading, error, refetch } = useAsyncData(
    () => playerService.getPlayer(playerId),
    [playerId]
  );

  if (loading) return <LoadingPanel label="Compiling player telemetry profile..." />;
  if (error) return <ErrorBanner message={error} onRetry={refetch} />;

  return <PlayerProfile profile={data} />;
}
