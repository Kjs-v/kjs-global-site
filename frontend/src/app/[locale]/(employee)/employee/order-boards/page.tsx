'use client';
// Order boards I am a member of.
import { BoardList } from '@/features/boards/BoardDetail';
import { PageTitle } from '@/shared/ui/ui';
import { useLoad } from '@/shared/lib/use-load';
import { type BoardSummary } from '@/features/boards/api';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';

export default function MyBoards() {
  const { data: boards, error: loadErr, load } = useLoad<BoardSummary[]>('/boards');
  return (
    <div className="space-y-6">
      <PageTitle title="My order boards" sub="Boards you are on. Everyone on a board can see and update it." />
      {loadErr ? <LoadError error={loadErr} onRetry={load} /> : boards === null ? <Loading /> : <BoardList base="/employee/order-boards" boards={boards} />}
    </div>
  );
}
