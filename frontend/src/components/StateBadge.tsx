/** Status badge. Color is never the only cue: the exact API status string is always printed. */

export const KNOWN_STATES = [
  'proposed',
  'approved',
  'rejected',
  'executing',
  'succeeded',
  'failed',
  'unknown_outcome',
  'awaiting_review',
  'queued',
  'running',
  'completed',
  'cancelled',
  'timed_out',
  'pending',
  'expired',
] as const;

export type KnownState = (typeof KNOWN_STATES)[number];

/** CSS class for a state. Unknown strings fall back to a neutral class that still shows the text. */
export function stateClass(status: string): string {
  return (KNOWN_STATES as readonly string[]).includes(status) ? `state-${status}` : 'state-unknown';
}

export function StateBadge({ status }: { status: string }) {
  return (
    <span className={`state-badge ${stateClass(status)}`} data-state={status}>
      <span className="state-text">{status}</span>
    </span>
  );
}
