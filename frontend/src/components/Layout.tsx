import type { ReactNode } from 'react';
import { NavLink } from 'react-router-dom';
import { DOMAIN_NAV, KNOWLEDGE_BASE_LABEL, KNOWLEDGE_NAV } from '../nav';
import { RoleSwitcher } from './RoleSwitcher';

export function Layout({ children }: { children: ReactNode }) {
  return (
    <div className="app-shell">
      <header className="top-bar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true" />
          <div>
            <div className="brand-title">Supply Chain Graph Intelligence</div>
            <div className="brand-sub muted small">Demo with synthetic fixtures. Tenant: acme-manufacturing</div>
          </div>
        </div>
        <RoleSwitcher />
      </header>
      <div className="body-grid">
        <nav className="sidebar" aria-label="Primary">
          <ul className="nav-list">
            {DOMAIN_NAV.map((item) => (
              <li key={item.path}>
                <NavLink to={item.path} end={item.path === '/'} className="nav-link">
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
          <section aria-labelledby="kb-heading" className="kb-section">
            <h2 id="kb-heading" className="nav-heading">
              {KNOWLEDGE_BASE_LABEL}
            </h2>
            <ul className="nav-list">
              {KNOWLEDGE_NAV.map((item) => (
                <li key={item.path}>
                  <NavLink to={item.path} className="nav-link nav-sub">
                    {item.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </section>
        </nav>
        <main className="content" id="main">
          {children}
        </main>
      </div>
    </div>
  );
}
