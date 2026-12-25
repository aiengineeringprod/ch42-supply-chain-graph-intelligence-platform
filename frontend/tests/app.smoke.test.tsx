import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../src/App';

const SUMMARY = {
  nodes: 42,
  edges_latest_snapshot: 57,
  risk_events: 3,
  impact_assessments: 2,
  scenarios: 1,
  documents_chunks: 12,
  workflow_runs: 4,
  audit_events: 90,
  mitigations_by_status: { proposed: 2 },
  risk_by_severity: { '4': 3 },
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

describe('App smoke test with a stubbed API', () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/v1/auth/dev-token')) return jsonResponse({ access_token: 'stub-token', token_type: 'bearer', issuer: 'x', note: 'x' });
        if (url.endsWith('/v1/dashboard/summary')) return jsonResponse(SUMMARY);
        return jsonResponse({ items: [], limit: 20, offset: 0, total: 0 });
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('bootstraps a demo token and renders the dashboard counters', async () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );
    expect(screen.getByRole('heading', { name: 'Dashboard' })).toBeInTheDocument();
    // The counter tweens for about 900 ms, so allow more than the default 1 s wait.
    await waitFor(() => expect(screen.getByText('Graph nodes').closest('.tile')).toHaveTextContent('42'), { timeout: 4000 });
    expect(window.sessionStorage.getItem('scgip.session')).toContain('stub-token');
  });

  it('renders a Knowledge Base deep link through the router', () => {
    render(
      <MemoryRouter initialEntries={['/kb/check']}>
        <App />
      </MemoryRouter>,
    );
    expect(screen.getByRole('heading', { name: 'Check My Understanding' })).toBeInTheDocument();
  });
});
