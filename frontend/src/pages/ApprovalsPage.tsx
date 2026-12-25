import { useState, type FormEvent } from 'react';
import { apiPost, apiRequest, ApiError } from '../api/client';
import { useSession } from '../api/session';
import type { Approval, Mitigation, Page, SubmitResult } from '../api/types';
import { errorMessage, useAsync } from '../api/useAsync';
import { CopyButton } from '../components/CopyButton';
import { ErrorBanner } from '../components/ErrorBanner';
import { StateBadge } from '../components/StateBadge';

/** Idempotency keys must be at least 8 characters. A UUID is generated per attempt. */
export function newIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  return `key-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

interface IssuedToken {
  approvalId: string;
  token: string;
}

interface SubmitOutcome {
  httpStatus: number;
  result: SubmitResult;
}

function DecisionPanel({ token, approvals, onIssued }: { token: string; approvals: Approval[]; onIssued: (t: IssuedToken) => void }) {
  const pending = approvals.filter((a) => a.status === 'pending');
  const [approvalId, setApprovalId] = useState('');
  const [decision, setDecision] = useState<'approve' | 'reject'>('approve');
  const [reason, setReason] = useState('Reviewed against the impact paths and scenario checks.');
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function decide(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const out = await apiPost<Approval>(`/v1/approvals/${approvalId}/decision`, token, { decision, reason });
      if (out.approval_token) {
        onIssued({ approvalId: out.id, token: out.approval_token });
        setMessage('Approved. The approval token is shown once below. Copy it now.');
      } else {
        setMessage(`Decision recorded: ${out.status}.`);
      }
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <form className="card" onSubmit={decide} aria-labelledby="decide-title">
      <h2 id="decide-title">Decide an approval</h2>
      <p className="small muted">Only a procurement manager who is not the requester can decide. Switch role in the top bar if needed.</p>
      {error ? <ErrorBanner message={error} /> : null}
      {message ? <p className="banner banner-info" role="status">{message}</p> : null}
      <div className="form-row">
        <div className="field">
          <label htmlFor="decide-approval">Pending approval</label>
          <select id="decide-approval" value={approvalId} onChange={(e) => setApprovalId(e.target.value)} required>
            <option value="">Choose</option>
            {pending.map((a) => (
              <option key={a.id} value={a.id}>
                {a.id.slice(0, 8)} for proposal {a.proposal_id.slice(0, 8)}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="decide-kind">Decision</label>
          <select id="decide-kind" value={decision} onChange={(e) => setDecision(e.target.value as 'approve' | 'reject')}>
            <option value="approve">approve</option>
            <option value="reject">reject</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="decide-reason">Reason</label>
          <input id="decide-reason" value={reason} minLength={3} maxLength={500} onChange={(e) => setReason(e.target.value)} required />
        </div>
        <button type="submit" className="btn btn-primary" disabled={!approvalId}>
          Record decision
        </button>
      </div>
    </form>
  );
}

function SubmitPanel({ token, proposals, issued }: { token: string; proposals: Mitigation[]; issued: IssuedToken | null }) {
  const approved = proposals.filter((p) => p.status === 'approved');
  const [proposalId, setProposalId] = useState('');
  const [approvalId, setApprovalId] = useState('');
  const [approvalToken, setApprovalToken] = useState('');
  const [idempotencyKey, setIdempotencyKey] = useState<string>(() => newIdempotencyKey());
  const [outcome, setOutcome] = useState<SubmitOutcome | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const effectiveApprovalId = approvalId || issued?.approvalId || '';
  const effectiveToken = approvalToken || issued?.token || '';

  async function submit(reuseKey: boolean) {
    const key = reuseKey ? idempotencyKey : newIdempotencyKey();
    setIdempotencyKey(key);
    setBusy(true);
    setError(null);
    try {
      const res = await apiRequest<SubmitResult>(`/v1/mitigations/${proposalId}/submit`, {
        method: 'POST',
        token,
        headers: {
          'Idempotency-Key': key,
          'X-Approval-Id': effectiveApprovalId,
          'X-Approval-Token': effectiveToken,
        },
        acceptStatuses: [200, 202, 409, 422],
      });
      setOutcome({ httpStatus: res.status, result: res.body });
    } catch (err) {
      setOutcome(null);
      setError(err instanceof ApiError ? err.message : errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void submit(false);
  }

  return (
    <form className="card" onSubmit={onSubmit} aria-labelledby="submit-title">
      <h2 id="submit-title">Submit to the ERP sandbox</h2>
      <p className="small muted">
        The approval token is single-use and bound to this exact action. The same Idempotency-Key replays the stored outcome. A 202
        unknown_outcome must be reconciled, never resubmitted.
      </p>
      {error ? <ErrorBanner message={error} /> : null}
      <div className="form-row">
        <div className="field">
          <label htmlFor="submit-proposal">Approved proposal</label>
          <select id="submit-proposal" value={proposalId} onChange={(e) => setProposalId(e.target.value)} required>
            <option value="">Choose</option>
            {approved.map((p) => (
              <option key={p.id} value={p.id}>
                {p.id.slice(0, 8)} {p.action_type}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="submit-approval-id">X-Approval-Id</label>
          <input id="submit-approval-id" value={effectiveApprovalId} onChange={(e) => setApprovalId(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="submit-token">X-Approval-Token</label>
          <input
            id="submit-token"
            value={effectiveToken}
            onChange={(e) => setApprovalToken(e.target.value)}
            autoComplete="off"
            spellCheck={false}
          />
        </div>
      </div>
      <div className="form-row">
        <span className="small">
          Idempotency-Key: <code className="mono">{idempotencyKey}</code>
        </span>
        <button type="submit" className="btn btn-primary" disabled={busy || !proposalId || !effectiveToken || !effectiveApprovalId}>
          {busy ? 'Submitting' : 'Submit'}
        </button>
        <button type="button" className="btn btn-secondary" disabled={busy || !proposalId} onClick={() => void submit(true)}>
          Replay with same key
        </button>
      </div>
      {outcome ? (
        <div className="banner banner-info rise" role="status">
          HTTP {outcome.httpStatus}: <StateBadge status={outcome.result.status} />
          {outcome.result.external_ref ? <span> External ref {outcome.result.external_ref}</span> : null}
          {outcome.result.detail ? <span> {outcome.result.detail}</span> : null}
        </div>
      ) : null}
    </form>
  );
}

export function ApprovalsPage() {
  const { token } = useSession();
  const [issued, setIssued] = useState<IssuedToken | null>(null);
  const [requestError, setRequestError] = useState<string | null>(null);
  const [requestMessage, setRequestMessage] = useState<string | null>(null);
  const [proposalId, setProposalId] = useState('');
  const [reason, setReason] = useState('Single supplier disruption; reroute to alternate with capacity.');
  const [version, setVersion] = useState(0);

  const proposals = useAsync<Page<Mitigation>>(
    token ? () => apiRequest<Page<Mitigation>>('/v1/mitigations?limit=50', { token }).then((r) => r.body) : null,
    [token, version],
  );
  const approvals = useAsync<Approval[]>(
    token ? () => apiRequest<Approval[]>('/v1/approvals', { token }).then((r) => r.body) : null,
    [token, version],
  );

  async function requestApproval(e: FormEvent) {
    e.preventDefault();
    if (!token) return;
    setRequestError(null);
    setRequestMessage(null);
    try {
      const a = await apiPost<Approval>('/v1/approvals', token, { proposal_id: proposalId, reason });
      setRequestMessage(`Approval ${a.id.slice(0, 8)} requested (${a.status}).`);
      setVersion((v) => v + 1);
    } catch (err) {
      setRequestError(errorMessage(err));
    }
  }

  if (!token) return <p role="status">Requesting a demo token.</p>;
  const draftable = (proposals.data?.items ?? []).filter((p) => p.status === 'proposed');

  return (
    <section aria-labelledby="approvals-title">
      <h1 id="approvals-title">Approvals and Gate</h1>
      <p className="muted">A human approval is the only path to an external effect. LLM output cannot authorise an action.</p>
      {proposals.error ? <ErrorBanner message={proposals.error} /> : null}
      <form className="card" onSubmit={requestApproval} aria-labelledby="request-title">
        <h2 id="request-title">Request approval</h2>
        {requestError ? <ErrorBanner message={requestError} /> : null}
        {requestMessage ? <p className="banner banner-info" role="status">{requestMessage}</p> : null}
        <div className="form-row">
          <div className="field">
            <label htmlFor="request-proposal">Proposal (status proposed)</label>
            <select id="request-proposal" value={proposalId} onChange={(e) => setProposalId(e.target.value)} required>
              <option value="">Choose</option>
              {draftable.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.id.slice(0, 8)} {p.action_type}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="request-reason">Reason</label>
            <input id="request-reason" value={reason} minLength={3} maxLength={500} onChange={(e) => setReason(e.target.value)} required />
          </div>
          <button type="submit" className="btn btn-primary" disabled={!proposalId}>
            Request approval
          </button>
        </div>
      </form>
      <div className="card">
        <h2>Approvals</h2>
        {approvals.error ? <ErrorBanner message={approvals.error} /> : null}
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Approval</th>
                <th scope="col">Proposal</th>
                <th scope="col">Status</th>
                <th scope="col">Requester</th>
                <th scope="col">Approver</th>
              </tr>
            </thead>
            <tbody>
              {(approvals.data ?? []).map((a) => (
                <tr key={a.id}>
                  <td className="mono small">{a.id.slice(0, 8)}</td>
                  <td className="mono small">{a.proposal_id.slice(0, 8)}</td>
                  <td>
                    <StateBadge status={a.status} />
                  </td>
                  <td className="small">{a.requester}</td>
                  <td className="small">{a.approver ?? '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <DecisionPanel token={token} approvals={approvals.data ?? []} onIssued={setIssued} />
      {issued ? (
        <div className="card rise" role="region" aria-labelledby="token-title">
          <h2 id="token-title">One-time approval token</h2>
          <div className="banner banner-warn" role="alert">
            This token is shown once. It is not stored by the page and cannot be shown again. Copy it now, then submit.
          </div>
          <div className="copy-box">
            <code>{issued.token}</code>
            <CopyButton value={issued.token} label="Copy approval token" />
          </div>
        </div>
      ) : null}
      <SubmitPanel token={token} proposals={proposals.data?.items ?? []} issued={issued} />
    </section>
  );
}
