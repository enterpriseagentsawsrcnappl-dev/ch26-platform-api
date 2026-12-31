export interface QuizQuestion {
  id: string;
  question: string;
  options: [string, string, string, string];
  /** Index into options of the single correct answer. */
  answer: 0 | 1 | 2 | 3;
  explanation: string;
}

/** Check My Understanding. Each question is answerable from the code or the README. */
export const QUIZ: QuizQuestion[] = [
  {
    id: 'q-tenant',
    question: 'Where does the API decide which tenant a request belongs to?',
    options: [
      'From a tenant_id field in the request body',
      'From a tenant header that the client chooses',
      'From the tid claim of the verified bearer token, checked against the user row',
      'From the first segment of the URL path',
    ],
    answer: 2,
    explanation: 'decode_token reads the tid claim and resolve_principal checks it against the user record. Input models forbid unknown fields, so a tenant_id in a body is a 422.',
  },
  {
    id: 'q-reuse',
    question: 'A client sends the same Idempotency-Key with a different request body. What happens?',
    options: [
      'A new run is created with status 202',
      'The request is refused with 409 IDEMPOTENCY_KEY_REUSED',
      'The original run is returned with status 200',
      'The request is refused with 400 BAD_REQUEST',
    ],
    answer: 1,
    explanation: 'tools.create_run compares the stored request_digest with the digest of the new agent id and input. A mismatch raises 409 IDEMPOTENCY_KEY_REUSED. A matching body gets the original run.',
  },
  {
    id: 'q-status',
    question: 'What status code does the first successful POST /v1/agents/{agent_id}/runs return?',
    options: ['200', '201', '202', '204'],
    answer: 2,
    explanation: 'The create_run route declares status_code=202. A replayed request returns 200 with the Idempotent-Replayed header.',
  },
  {
    id: 'q-perm',
    question: 'Which permission does DELETE /v1/users/{user_id} check?',
    options: ['users:read', 'users:write', 'users:delete', 'platform_admin (a role)'],
    answer: 2,
    explanation: 'The users router uses require("users:delete") on the delete route. Permissions are named per action; a role is a set of them, not a permission.',
  },
  {
    id: 'q-anon',
    question: 'What does GET /v1/agents return when no Authorization header is sent?',
    options: ['200 with an empty list', '401 UNAUTHENTICATED', '403 FORBIDDEN', '404 NOT_FOUND'],
    answer: 1,
    explanation: 'current_principal raises AppError(401, "UNAUTHENTICATED", ...) when credentials are missing. Deny by default means no data is returned.',
  },
  {
    id: 'q-cancel',
    question: 'A run is cancelled while the executor is still working. Why does the run stay cancelled when the executor finishes?',
    options: [
      'The executor deletes the run row',
      'The MCP server blocks the write',
      'The database locks the row for the whole request',
      '_finish re-reads the run and writes a result only while its status is running',
    ],
    answer: 3,
    explanation: 'app/agent.py _finish returns the current row unchanged unless its status is running, so the cancellation is kept.',
  },
  {
    id: 'q-seed',
    question: 'Where is demo seed data refused in production?',
    options: [
      'Only in the Dockerfile',
      'Only in the README instructions',
      'In the Settings validator at startup, and again inside seed_demo',
      'In the migration SQL',
    ],
    answer: 2,
    explanation: 'config.py rejects PLATFORM_DEMO_SEED=true when the environment is production, and seed.py raises DemoSeedRefused as a second guard.',
  },
  {
    id: 'q-error',
    question: 'What shape does every error response from this API use?',
    options: [
      '{"error": "text"}',
      '{"code", "message", "details"}',
      'Plain text with the status line',
      '{"status", "detail"}',
    ],
    answer: 1,
    explanation: 'errors.error_body builds {code, message, details}. The exception handlers in main.py use it for AppError, validation and HTTP errors.',
  },
  {
    id: 'q-model',
    question: 'Which model does the run executor use in this project?',
    options: [
      'A hosted model through Amazon Bedrock',
      'A LangGraph StateGraph with approval gates',
      'OfflineModel, a deterministic stand-in with no network call',
      'The MCP sampling feature of the client',
    ],
    answer: 2,
    explanation: 'llm.py defines OfflineModel and agent.py uses it by default. The README lists the hosted model adapter as not included.',
  },
];
