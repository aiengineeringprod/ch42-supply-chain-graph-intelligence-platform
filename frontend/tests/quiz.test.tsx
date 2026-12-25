import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QUIZ } from '../src/content/quiz';
import { CheckUnderstandingPage } from '../src/pages/kb/CheckUnderstandingPage';

describe('Check My Understanding content', () => {
  it('has at least seven questions with unique ids', () => {
    expect(QUIZ.length).toBeGreaterThanOrEqual(7);
    expect(new Set(QUIZ.map((q) => q.id)).size).toBe(QUIZ.length);
  });

  it('gives every question exactly four options and a valid answer index', () => {
    for (const q of QUIZ) {
      expect(q.options).toHaveLength(4);
      expect(q.answer).toBeGreaterThanOrEqual(0);
      expect(q.answer).toBeLessThanOrEqual(3);
      expect(q.explanation.length).toBeGreaterThan(20);
    }
  });

  it('renders four radio choices for every question', () => {
    render(
      <MemoryRouter>
        <CheckUnderstandingPage />
      </MemoryRouter>,
    );
    const radios = screen.getAllByRole('radio');
    expect(radios).toHaveLength(QUIZ.length * 4);
  });
});
