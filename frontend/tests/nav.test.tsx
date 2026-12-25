import { describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { Layout } from '../src/components/Layout';
import { DOMAIN_NAV, FULL_NAV, KNOWLEDGE_NAV } from '../src/nav';

vi.mock('../src/api/session', () => ({
  ROLES: ['viewer', 'analyst', 'procurement_manager'],
  useSession: () => ({ role: 'analyst', token: 'test-token', status: 'ready', error: null, switchRole: vi.fn() }),
}));

describe('left navigation contract', () => {
  it('lists the Knowledge Base sub-menu in exactly the required order', () => {
    expect(KNOWLEDGE_NAV.map((i) => i.label)).toEqual([
      'Term glossary',
      'About this Project',
      'Tools & Frameworks',
      'Explain the Code',
      'API Reference',
      'Check My Understanding',
    ]);
  });

  it('ends the whole menu with Check My Understanding and puts domain menus first', () => {
    expect(FULL_NAV[FULL_NAV.length - 1]?.label).toBe('Check My Understanding');
    expect(FULL_NAV.slice(0, DOMAIN_NAV.length)).toEqual([...DOMAIN_NAV]);
    expect(DOMAIN_NAV.map((i) => i.label)).toEqual([
      'Dashboard',
      'Graph Explorer',
      'Risk Events & Workflow',
      'Impact & Scenarios',
      'Approvals & Gate',
      'Mitigations',
      'Audit',
      'Ingestion & Search',
    ]);
  });

  it('renders the Knowledge Base group with the same order in the DOM', () => {
    render(
      <MemoryRouter>
        <Layout>
          <p>content</p>
        </Layout>
      </MemoryRouter>,
    );
    const nav = screen.getByRole('navigation', { name: 'Primary' });
    const kb = within(nav).getByRole('heading', { name: 'Knowledge Base' }).closest('section');
    expect(kb).not.toBeNull();
    const kbLinks = within(kb as HTMLElement).getAllByRole('link').map((a) => a.textContent);
    expect(kbLinks).toEqual(KNOWLEDGE_NAV.map((i) => i.label));
    const allLinks = within(nav).getAllByRole('link').map((a) => a.textContent);
    expect(allLinks[allLinks.length - 1]).toBe('Check My Understanding');
  });
});
