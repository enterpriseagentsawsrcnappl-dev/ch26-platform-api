import { useMemo, useState } from 'react';
import { Card, PageHeader } from '../components/ui';
import { QUIZ } from '../content/quizzes';
import { scoreQuiz } from '../lib/helpers';

const LETTERS = ['A', 'B', 'C', 'D'];

/** Check My Understanding: multiple choice, scored when the user submits. */
export function LearnPage() {
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [submitted, setSubmitted] = useState(false);
  const score = useMemo(() => scoreQuiz(QUIZ, answers), [answers]);
  const complete = score.answered === score.total;

  const pick = (id: string, index: number) => {
    if (submitted) return;
    setAnswers((prev) => ({ ...prev, [id]: index }));
  };

  const reset = () => {
    setAnswers({});
    setSubmitted(false);
  };

  return (
    <>
      <PageHeader
        eyebrow="Learn"
        title="Check My Understanding"
        subtitle={`${QUIZ.length} questions answerable from this project's code and README. Choose one option per question, then submit.`}
      />

      <Card delay={0}>
        <div className="quiz-progress" aria-hidden="true">
          <div className="quiz-progress-fill" style={{ width: `${Math.round((score.answered / score.total) * 100)}%` }} />
        </div>
        <p className="small muted" aria-live="polite">
          {score.answered} of {score.total} answered
          {submitted && ` · score ${score.correct} of ${score.total} (${score.percent}%)`}
        </p>
      </Card>

      {QUIZ.map((q, qi) => {
        const picked = answers[q.id];
        return (
          <Card key={q.id} delay={Math.min(qi * 50, 500)} title={`${qi + 1}. ${q.question}`}>
            <div className="stack" role="radiogroup" aria-label={q.question}>
              {q.options.map((opt, oi) => {
                const isPicked = picked === oi;
                const correct = submitted && oi === q.answer;
                const wrong = submitted && isPicked && oi !== q.answer;
                return (
                  <button
                    key={opt}
                    type="button"
                    role="radio"
                    aria-checked={isPicked}
                    className={`option ${correct ? 'option-correct' : ''} ${wrong ? 'option-wrong' : ''}`}
                    onClick={() => pick(q.id, oi)}
                    disabled={submitted}
                  >
                    <span className="option-letter" aria-hidden="true">{LETTERS[oi]}</span>
                    <span>{opt}</span>
                  </button>
                );
              })}
            </div>
            {submitted && (
              <p className="small" style={{ marginTop: 10 }}>
                <strong>{picked === q.answer ? 'Correct.' : 'Not quite.'}</strong> {q.explanation}
              </p>
            )}
          </Card>
        );
      })}

      <div className="row">
        {!submitted ? (
          <button type="button" className="btn btn-primary" disabled={!complete} onClick={() => setSubmitted(true)}>
            Submit answers
          </button>
        ) : (
          <button type="button" className="btn" onClick={reset}>
            Try again
          </button>
        )}
        {!complete && !submitted && <span className="small muted">Answer every question to submit.</span>}
      </div>
    </>
  );
}
