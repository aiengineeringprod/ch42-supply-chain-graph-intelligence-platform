import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { GLOSSARY } from '../src/content/glossary';
import { GlossaryPage, filterGlossary } from '../src/pages/kb/GlossaryPage';

describe('glossary', () => {
  it('contains at least 25 terms with definitions', () => {
    expect(GLOSSARY.length).toBeGreaterThanOrEqual(25);
    for (const t of GLOSSARY) expect(t.definition.length).toBeGreaterThan(10);
  });

  it('filters by term, definition and category', () => {
    expect(filterGlossary(GLOSSARY, 'idempotency').map((t) => t.term)).toContain('Idempotency key');
    expect(filterGlossary(GLOSSARY, '').length).toBe(GLOSSARY.length);
    expect(filterGlossary(GLOSSARY, 'zzz-no-such-term')).toEqual([]);
  });

  it('filters the rendered list when the search box changes', () => {
    render(
      <MemoryRouter>
        <GlossaryPage />
      </MemoryRouter>,
    );
    expect(screen.getByText('Supplier')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Search terms'), { target: { value: 'pgvector' } });
    expect(screen.getByText('pgvector')).toBeInTheDocument();
    expect(screen.queryByText('Supplier')).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(`Showing ${filterGlossary(GLOSSARY, 'pgvector').length} of ${GLOSSARY.length} terms`);
  });
});
