import { fireEvent, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { LearnPage } from './LearnPage';
import { QUIZ } from '../content/quizzes';
import { renderWithProviders } from '../test/render';

describe('LearnPage (Check My Understanding)', () => {
  it('shows at least seven questions, each with four options', () => {
    renderWithProviders(<LearnPage />);
    expect(QUIZ.length).toBeGreaterThanOrEqual(7);
    const groups = screen.getAllByRole('radiogroup');
    expect(groups).toHaveLength(QUIZ.length);
    for (const g of groups) expect(within(g).getAllByRole('radio')).toHaveLength(4);
  });

  it('keeps submit disabled until every question is answered, then scores the answers', () => {
    renderWithProviders(<LearnPage />);
    const submit = screen.getByRole('button', { name: 'Submit answers' });
    expect((submit as HTMLButtonElement).disabled).toBe(true);

    QUIZ.forEach((q, qi) => {
      const group = screen.getAllByRole('radiogroup')[qi];
      const radios = within(group).getAllByRole('radio');
      fireEvent.click(radios[q.answer]); // always the correct option
    });
    expect((submit as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(submit);
    expect(screen.getByText(new RegExp(`score ${QUIZ.length} of ${QUIZ.length} \\(100%\\)`))).toBeTruthy();
    expect(screen.getAllByText('Correct.')).toHaveLength(QUIZ.length);
  });

  it('marks a wrong choice and resets on try again', () => {
    renderWithProviders(<LearnPage />);
    const first = QUIZ[0];
    const groups = screen.getAllByRole('radiogroup');
    const wrong = (first.answer + 1) % 4;
    for (const [qi, q] of QUIZ.entries()) {
      const radios = within(groups[qi]).getAllByRole('radio');
      fireEvent.click(radios[qi === 0 ? wrong : q.answer]);
    }
    fireEvent.click(screen.getByRole('button', { name: 'Submit answers' }));
    expect(screen.getByText(/Not quite\./)).toBeTruthy();
    const pct = Math.round(((QUIZ.length - 1) / QUIZ.length) * 100);
    expect(screen.getByText(new RegExp(`score ${QUIZ.length - 1} of ${QUIZ.length} \\(${pct}%\\)`))).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(screen.getByText(new RegExp(`0 of ${QUIZ.length} answered`))).toBeTruthy();
  });
});
