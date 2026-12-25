export const WORKFLOW_STEPS = [
  'validate_request',
  'resolve_entities',
  'validate_graph',
  'classify_risk',
  'impact_analysis',
  'plan_scenario',
  'draft_mitigation',
  'await_review',
] as const;

interface StepProgressProps {
  /** Node names that have a recorded transition. */
  visited: ReadonlySet<string>;
  /** Node currently checkpointed on the run. */
  current: string | null;
  steps?: readonly string[];
}

export type StepState = 'done' | 'current' | 'pending';

export function stepStates(steps: readonly string[], visited: ReadonlySet<string>, current: string | null): StepState[] {
  return steps.map((s) => {
    if (s === current) return 'current';
    if (visited.has(s)) return 'done';
    return 'pending';
  });
}

const STATE_TEXT: Record<StepState, string> = { done: 'completed', current: 'current', pending: 'pending' };

export function StepProgress({ visited, current, steps = WORKFLOW_STEPS }: StepProgressProps) {
  const states = stepStates(steps, visited, current);
  const doneCount = states.filter((s) => s === 'done').length;
  return (
    <div>
      <p className="small muted">
        {doneCount} of {steps.length} nodes completed
      </p>
      <ol className="steps" aria-label="Workflow steps">
        {steps.map((name, i) => {
          const state = states[i] ?? 'pending';
          return (
            <li key={name} className={`step ${state}`} aria-current={state === 'current' ? 'step' : undefined}>
              <div className="step-label">{name}</div>
              <div className="step-state">{STATE_TEXT[state]}</div>
              <div className="step-track" aria-hidden="true">
                <div className="step-fill" />
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
