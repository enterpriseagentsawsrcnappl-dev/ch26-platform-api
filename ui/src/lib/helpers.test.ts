import { describe, expect, it } from 'vitest';
import { countBy, hasPermission, percent, scoreQuiz } from './helpers';
import { ALICE } from '../test/render';

describe('helpers', () => {
  it('denies by default when there is no principal', () => {
    expect(hasPermission(null, 'agents:read')).toBe(false);
    expect(hasPermission(ALICE, 'agents:read')).toBe(true);
    const reader = { ...ALICE, permissions: ['agents:read'] };
    expect(hasPermission(reader, 'users:delete')).toBe(false);
  });

  it('counts and computes percentages without dividing by zero', () => {
    expect(countBy(['a', 'b', 'a'], (s) => s)).toEqual({ a: 2, b: 1 });
    expect(percent(1, 4)).toBe(25);
    expect(percent(3, 0)).toBe(0);
  });

  it('scores quiz answers and counts unanswered questions as wrong', () => {
    const qs = [{ id: 'x', answer: 1 }, { id: 'y', answer: 2 }, { id: 'z', answer: 0 }];
    expect(scoreQuiz(qs, { x: 1, y: 0 })).toEqual({ correct: 1, total: 3, answered: 2, percent: 33 });
  });
});
