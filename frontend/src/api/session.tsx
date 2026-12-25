import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { requestDevToken } from './client';

export const ROLES = ['viewer', 'analyst', 'procurement_manager'] as const;
export type Role = (typeof ROLES)[number];

const STORAGE_KEY = 'scgip.session';
export const DEFAULT_ROLE: Role = 'analyst';

interface StoredSession {
  role: Role;
  token: string;
}

// The token lives in module memory and is mirrored to sessionStorage so a reload keeps the role.
// It is a short-lived demo token, never a secret from configuration, and is never written to localStorage.
let memorySession: StoredSession | null = null;

function isRole(value: unknown): value is Role {
  return typeof value === 'string' && (ROLES as readonly string[]).includes(value);
}

function readStored(): StoredSession | null {
  if (typeof window === 'undefined') return null;
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (parsed && typeof parsed === 'object') {
      const p = parsed as Record<string, unknown>;
      if (isRole(p.role) && typeof p.token === 'string') return { role: p.role, token: p.token };
    }
  } catch {
    // Corrupt storage is ignored; a fresh token is requested.
  }
  return null;
}

export function getStoredSession(): StoredSession | null {
  return memorySession ?? readStored();
}

export function storeSession(session: StoredSession): void {
  memorySession = session;
  try {
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  } catch {
    // Storage may be unavailable (private mode); memory copy still works for this page.
  }
}

export function clearStoredSession(): void {
  memorySession = null;
  try {
    window.sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // ignore
  }
}

export interface SessionValue {
  role: Role;
  token: string | null;
  status: 'idle' | 'loading' | 'ready' | 'error';
  error: string | null;
  switchRole: (role: Role) => Promise<void>;
}

const SessionContext = createContext<SessionValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const initial = getStoredSession();
  const [role, setRole] = useState<Role>(initial?.role ?? DEFAULT_ROLE);
  const [token, setToken] = useState<string | null>(initial?.token ?? null);
  const [status, setStatus] = useState<SessionValue['status']>(initial ? 'ready' : 'idle');
  const [error, setError] = useState<string | null>(null);

  const switchRole = useCallback(async (next: Role) => {
    setStatus('loading');
    setError(null);
    try {
      const access = await requestDevToken(next);
      storeSession({ role: next, token: access });
      setRole(next);
      setToken(access);
      setStatus('ready');
    } catch (err) {
      setStatus('error');
      setError(err instanceof Error ? err.message : 'Could not obtain a demo token');
    }
  }, []);

  useEffect(() => {
    if (!initial) void switchRole(DEFAULT_ROLE);
    // Run once on mount; later role changes go through switchRole.
  }, []);

  const value = useMemo<SessionValue>(
    () => ({ role, token, status, error, switchRole }),
    [role, token, status, error, switchRole],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error('useSession must be used inside SessionProvider');
  return ctx;
}
