import { useState } from 'react';
import { QUIZ } from '../../content/quiz';

export function CheckUnderstandingPage() {
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const answered = Object.keys(answers).length;
  const score = QUIZ.reduce((n, q) => (answers[q.id] === q.answer ? n + 1 : n), 0);
  const done = answered === QUIZ.length;

  function choose(questionId: string, index: number) {
    setAnswers((prev) => (prev[questionId] !== undefined ? prev : { ...prev, [questionId]: index }));
  }

  return (
    <section aria-labelledby="quiz-title">
      <h1 id="quiz-title">Check My Understanding</h1>
      <p className="muted">
        {QUIZ.length} questions about this project's design. Pick one answer per question to see feedback. An answer is locked once chosen.
      </p>
      <div className="progress-bar" role="progressbar" aria-label="Questions answered" aria-valuemin={0} aria-valuemax={QUIZ.length} aria-valuenow={answered}>
        <div className="progress-fill" style={{ width: `${(answered / QUIZ.length) * 100}%` }} />
      </div>
      <p className="small muted" role="status">
        {answered} of {QUIZ.length} answered
      </p>
      {QUIZ.map((q, qi) => {
        const chosen = answers[q.id];
        return (
          <fieldset className="card" key={q.id}>
            <legend>
              <strong>
                Question {qi + 1}: {q.prompt}
              </strong>
            </legend>
            {q.options.map((opt, oi) => {
              const isChosen = chosen === oi;
              const cls = chosen === undefined ? '' : oi === q.answer ? ' correct' : isChosen ? ' incorrect' : '';
              return (
                <label key={opt} className={`quiz-option${cls}`}>
                  <input
                    type="radio"
                    name={q.id}
                    value={oi}
                    checked={isChosen}
                    disabled={chosen !== undefined}
                    onChange={() => choose(q.id, oi)}
                  />
                  <span>{opt}</span>
                </label>
              );
            })}
            {chosen !== undefined ? (
              <div className="feedback rise" role="status">
                <strong>{chosen === q.answer ? 'Correct.' : 'Not quite.'}</strong> {q.explanation}
              </div>
            ) : null}
          </fieldset>
        );
      })}
      {done ? (
        <div className="card rise" role="status">
          <h2>Score</h2>
          <p>
            You scored {score} out of {QUIZ.length}.
          </p>
          <button type="button" className="btn btn-secondary" onClick={() => setAnswers({})}>
            Start again
          </button>
        </div>
      ) : null}
    </section>
  );
}
