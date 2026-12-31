// Response shapes from the ch26 control-plane API (app/schemas.py). Kept by hand so the UI has no
// generated code to regenerate; src/test/openapi.fixture.json is the real /openapi.json output.

export interface ErrorEnvelope {
  code: string;
  message: string;
  details?: unknown;
  trace_id?: string;
}

export interface TokenOut {
  access_token: string;
  token_type?: string;
  expires_in: number;
}

/** GET /v1/auth/me: the verified caller. Roles and permissions come from the user row. */
export type Principal = {
  user_id: string;
  username: string;
  tenant_id: string;
  roles: string[];
  permissions: string[];
  clearance: string[];
};

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
}

export interface AgentOut {
  id: string;
  name: string;
  description: string;
  status: 'draft' | 'active' | 'disabled' | string;
  version: number;
}

export interface ToolOut {
  id: string;
  name: string;
  enabled: boolean;
  required_permissions: string[];
}

export interface KnowledgeSourceOut {
  id: string;
  name: string;
  classification: string;
}

export interface RunOut {
  id: string;
  agent_id: string;
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled' | string;
  error_code: string | null;
}

export interface UserOut {
  id: string;
  username: string;
  roles: string[];
}

export interface HealthOut {
  status: string;
}

export interface ReadyOut {
  status: string;
  checks: Record<string, string>;
}

export interface OpenApiOperation {
  tags?: string[];
  summary?: string;
  description?: string;
  parameters?: { name: string; in: string; required?: boolean; description?: string }[];
  requestBody?: { content?: Record<string, { schema?: { $ref?: string; type?: string } }> };
  responses?: Record<string, OpenApiResponse>;
}

export interface OpenApiResponse {
  description?: string;
  content?: Record<string, { schema?: { $ref?: string; type?: string } }>;
}

export type OpenApiPathItem = Partial<Record<'get' | 'post' | 'put' | 'patch' | 'delete', OpenApiOperation>>;

export interface OpenApiDocument {
  openapi: string;
  info: { title: string; version: string; description?: string };
  tags?: { name: string; description?: string }[];
  paths: Record<string, OpenApiPathItem>;
}
