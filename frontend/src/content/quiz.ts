export interface QuizQuestion {
  id: string;
  prompt: string;
  options: [string, string, string, string];
  answer: 0 | 1 | 2 | 3;
  explanation: string;
}

export const QUIZ: readonly QuizQuestion[] = [
  {
    id: 'traversal',
    prompt: 'Why is dependency traversal bounded in this project?',
    options: [
      'So that the database can skip indexes.',
      'So that a large or cyclic graph cannot make a recursive query run without limit; depth is capped from 1 to 6 and rows are capped.',
      'So that the UI can animate the graph more smoothly.',
      'So that each supplier appears only once in the answer.',
    ],
    answer: 1,
    explanation: 'The recursive CTE is capped by depth (max_depth from 1 to 6) and by row limits. A cycle or a very large graph therefore cannot run forever.',
  },
  {
    id: 'single-use',
    prompt: 'Why are approval tokens single-use?',
    options: [
      'To save storage space in the approvals table.',
      'So that one human decision authorises one exact action once, and a replayed or copied token cannot trigger the external effect again.',
      'Because the ERP sandbox only accepts one request per day.',
      'So that the UI can hide the token after a page reload.',
    ],
    answer: 1,
    explanation: 'The token is bound to the approved action hash and is consumed by the submit. Reuse would allow an action to happen that no human approved for that moment.',
  },
  {
    id: 'unknown-outcome',
    prompt: 'What does unknown_outcome mean for a mitigation?',
    options: [
      'The proposal was rejected by a procurement manager.',
      'The system cannot confirm whether the ERP change happened, so the proposal must be reconciled against the ERP record and must not be blindly resubmitted.',
      'The approval expired before anyone decided on it.',
      'The UI failed to render the status badge.',
    ],
    answer: 1,
    explanation: 'After a timeout the change may or may not have been applied. The state machine allows only reconciliation to succeeded or failed. Retrying could apply the change twice.',
  },
  {
    id: 'llm-authority',
    prompt: 'Why can LLM output never authorise an action?',
    options: [
      'Because models are too slow to run in production.',
      'Because model output is untrusted, advisory text. Authorisation comes from policy checks and a human approval token bound to the exact proposal.',
      'Because the LLM is only used for charts in this project.',
      'Because the database does not store text fields.',
    ],
    answer: 1,
    explanation: 'Agent outputs carry evidence and confidence for a reviewer. They cannot create an approval or a submit. Policy and the approval gate are enforced by the backend regardless of what text a model returns.',
  },
  {
    id: 'dev-issuer',
    prompt: 'Why is the dev token issuer refused when APP_ENV is production?',
    options: [
      'Because demo tokens are too large for production headers.',
      'Because the dev issuer is a synthetic, demo-only identity source. Runtime validation fails closed so that production never accepts it.',
      'Because production uses a different port for the API.',
      'Because dev tokens cannot carry a role claim.',
    ],
    answer: 1,
    explanation: 'AUTH_MODE=dev enables a demo issuer. The configuration check refuses that mode when APP_ENV=production, so the system fails closed rather than trusting a synthetic issuer.',
  },
  {
    id: 'idempotency-replay',
    prompt: 'What does an Idempotency-Key replay return?',
    options: [
      'A new ERP call with a new external reference every time.',
      'The stored outcome of the first submit with the same key, without repeating the external effect.',
      'Always a 422 validation error.',
      'The approval token again, so the action can run once more.',
    ],
    answer: 1,
    explanation: 'The key identifies the attempt. A replay with the same key returns the recorded result, so a retried HTTP call cannot cause a second change in the ERP.',
  },
  {
    id: 'tenant',
    prompt: 'Where does the tenant used for every query come from?',
    options: [
      'From a tenant_id query parameter that the client chooses.',
      'From the verified token claims, applied to every query, never from a client-chosen filter.',
      'From the browser local storage.',
      'From the graph node that is being viewed.',
    ],
    answer: 1,
    explanation: 'Tenant isolation depends on the verified principal. Client-supplied identifiers are looked up inside that tenant only, so a guessed id from another tenant is not found.',
  },
  {
    id: 'reconcile-rule',
    prompt: 'Which transitions are allowed from unknown_outcome in the mitigation state machine?',
    options: [
      'Back to executing, so that the submit is retried automatically.',
      'Only to succeeded or failed, after reconciliation against the ERP record.',
      'To proposed, so that a new approval is requested.',
      'To rejected, so that the record is deleted.',
    ],
    answer: 1,
    explanation: 'The validated state machine permits unknown_outcome to move only to succeeded or failed. Going back to executing would be a blind retry, which the design forbids.',
  },
];
