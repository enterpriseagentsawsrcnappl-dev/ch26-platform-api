import type { Principal } from '../api/types';

/** True when the signed-in principal holds the permission. Deny by default: no principal means no. */
export function hasPermission(user: Pick<Principal, 'permissions'> | null, permission: string): boolean {
  return !!user && user.permissions.includes(permission);
}

/** Counts items by a string key, keeping first-seen order. Used by the status cards. */
export function countBy<T>(items: T[], keyOf: (item: T) => string): Record<string, number> {
  const out: Record<string, number> = {};
  for (const item of items) {
    const key = keyOf(item);
    out[key] = (out[key] ?? 0) + 1;
  }
  return out;
}

/** Share of `part` in `total` as a whole percentage, 0 when total is 0. */
export function percent(part: number, total: number): number {
  return total <= 0 ? 0 : Math.round((part / total) * 100);
}

/** Scores answers given as { questionId: selectedOptionIndex }. Unanswered questions count as wrong. */
export function scoreQuiz(questions: { id: string; answer: number }[], answers: Record<string, number>) {
  const total = questions.length;
  const correct = questions.filter((q) => answers[q.id] === q.answer).length;
  const answered = questions.filter((q) => answers[q.id] !== undefined).length;
  return { correct, total, answered, percent: percent(correct, total) };
}
