import { describe, expect, it } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import toolsJson from '../src/generated/tools.json';
import { ToolsPage } from '../src/pages/kb/ToolsPage';

describe('Tools and Frameworks', () => {
  it('renders a table row for FastAPI and for PostgreSQL', () => {
    render(
      <MemoryRouter>
        <ToolsPage />
      </MemoryRouter>,
    );
    const table = screen.getByRole('table');
    expect(within(table).getByRole('columnheader', { name: 'Version' })).toBeInTheDocument();
    expect(screen.getByRole('row', { name: /^FastAPI/ })).toBeInTheDocument();
    expect(screen.getByRole('row', { name: /^PostgreSQL 16/ })).toBeInTheDocument();
  });

  it('takes every row from the generated file and marks pinned ranges', () => {
    expect(toolsJson.tools.length).toBeGreaterThanOrEqual(30);
    const fastapi = toolsJson.tools.find((t) => t.id === 'fastapi');
    expect(fastapi).toBeDefined();
    if (toolsJson.sources.requirementsLock === null) {
      expect(fastapi?.versionSource).toBe('pinned range');
    }
  });
});
