import { apiGet } from './client';
import { useAsync } from './useAsync';
import type { Page, SnapshotDetail, SnapshotSummary } from './types';

/** Lists snapshots (newest version first, per the backend ordering). */
export function useSnapshotList(token: string | null) {
  return useAsync(
    token ? () => apiGet<Page<SnapshotSummary>>('/v1/graph/snapshots?limit=20', token) : null,
    [token],
  );
}

/** Loads one snapshot with nodes and edges. */
export function useSnapshotDetail(token: string | null, snapshotId: string | null) {
  return useAsync(
    token && snapshotId ? () => apiGet<SnapshotDetail>(`/v1/graph/snapshots/${snapshotId}`, token) : null,
    [token, snapshotId],
  );
}
