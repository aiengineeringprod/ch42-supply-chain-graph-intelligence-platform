import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { StateBadge } from '../src/components/StateBadge';

const STATES = ['proposed', 'approved', 'executing', 'succeeded', 'failed', 'unknown_outcome'] as const;

describe('StateBadge', () => {
  it.each(STATES)('renders %s with its exact text and a state-specific class', (state) => {
    render(<StateBadge status={state} />);
    const badge = screen.getByText(state).closest('.state-badge');
    expect(badge).not.toBeNull();
    expect(badge).toHaveClass(`state-${state}`);
    expect(badge).toHaveAttribute('data-state', state);
  });

  it('gives each of the six required states a distinct class', () => {
    const classes = STATES.map((state) => {
      const { unmount, container } = render(<StateBadge status={state} />);
      const cls = container.querySelector('.state-badge')?.className ?? '';
      unmount();
      return cls;
    });
    expect(new Set(classes).size).toBe(STATES.length);
  });

  it('falls back to a neutral class for unknown strings but still shows the text', () => {
    render(<StateBadge status="mystery_status" />);
    const badge = screen.getByText('mystery_status').closest('.state-badge');
    expect(badge).toHaveClass('state-unknown');
  });
});
