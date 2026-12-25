import { ROLES, useSession, type Role } from '../api/session';

const LABELS: Record<Role, string> = {
  viewer: 'Viewer',
  analyst: 'Analyst',
  procurement_manager: 'Procurement manager',
};

export function RoleSwitcher() {
  const { role, status, error, switchRole } = useSession();
  return (
    <div className="role-switcher">
      <label htmlFor="role-select">Role</label>
      <select
        id="role-select"
        value={role}
        disabled={status === 'loading'}
        onChange={(e) => void switchRole(e.target.value as Role)}
      >
        {ROLES.map((r) => (
          <option key={r} value={r}>
            {LABELS[r]}
          </option>
        ))}
      </select>
      <span className="muted small" role="status">
        {status === 'loading' ? 'Requesting demo token' : status === 'error' ? `Token error: ${error ?? ''}` : 'Demo token ready'}
      </span>
    </div>
  );
}
