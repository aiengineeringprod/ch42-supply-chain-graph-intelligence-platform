/** Single source of truth for the left navigation. The order here is the order on screen. */

export interface NavItem {
  label: string;
  path: string;
}

export const DOMAIN_NAV: readonly NavItem[] = [
  { label: 'Dashboard', path: '/' },
  { label: 'Graph Explorer', path: '/graph' },
  { label: 'Risk Events & Workflow', path: '/risk' },
  { label: 'Impact & Scenarios', path: '/impact' },
  { label: 'Approvals & Gate', path: '/approvals' },
  { label: 'Mitigations', path: '/mitigations' },
  { label: 'Audit', path: '/audit' },
  { label: 'Ingestion & Search', path: '/ingestion' },
];

export const KNOWLEDGE_BASE_LABEL = 'Knowledge Base';

/** Exactly these six items, in this order. "Check My Understanding" must stay last in the whole menu. */
export const KNOWLEDGE_NAV: readonly NavItem[] = [
  { label: 'Term glossary', path: '/kb/glossary' },
  { label: 'About this Project', path: '/kb/about' },
  { label: 'Tools & Frameworks', path: '/kb/tools' },
  { label: 'Explain the Code', path: '/kb/code' },
  { label: 'API Reference', path: '/kb/api' },
  { label: 'Check My Understanding', path: '/kb/check' },
];

export const FULL_NAV: readonly NavItem[] = [...DOMAIN_NAV, ...KNOWLEDGE_NAV];
