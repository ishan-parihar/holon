import type {
  ActResult, AlertItem, AlertsDoc, ContractsDoc, Deck,
  EvolutionDoc, Health, ObjectivesDoc, RunsDoc, TopologyDoc,
  TopologyScope, ActionsDoc, ApiError as ApiErrorBody, BriefPayload,
  PluginsDoc, PluginPaneDoc
} from './types';

export class ApiError extends Error {
  code: string;
  status: number;
  fixHint?: string;
  constructor(status: number, err: ApiErrorBody['error']) {
    super(err.message);
    this.status = status;
    this.code = err.code;
    this.fixHint = err.fix_hint;
  }
}

export type SessionInfo = { token: string } & ActionsDoc;

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init
  });
  if (res.status === 401) {
    window.dispatchEvent(new CustomEvent('holon:unauth'));
    throw new ApiError(401, { code: 'unauthenticated', message: 'session expired' });
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const err = (body as ApiErrorBody | null)?.error
      ?? { code: `http_${res.status}`, message: res.statusText };
    throw new ApiError(res.status, err);
  }
  return body as T;
}

export const api = {
  health: () => req<Health>('/api/v1/health'),
  deck: () => req<Deck>('/api/v1/deck'),
  objectives: () => req<ObjectivesDoc>('/api/v1/objectives'),
  contracts: () => req<ContractsDoc>('/api/v1/contracts'),
  topology: () => req<TopologyDoc>('/api/v1/topology'),
  topologyScope: (scope: string) =>
    req<TopologyScope>(`/api/v1/topology/${encodeURIComponent(scope)}`),
  evolution: () => req<EvolutionDoc>('/api/v1/evolution'),
  runs: (q: { scope?: string; kind?: string; limit?: number; offset?: number } = {}) => {
    const p = new URLSearchParams();
    if (q.scope) p.set('scope', q.scope);
    if (q.kind) p.set('kind', q.kind);
    if (q.limit) p.set('limit', String(q.limit));
    if (q.offset) p.set('offset', String(q.offset));
    const s = p.toString();
    return req<RunsDoc>(`/api/v1/runs${s ? `?${s}` : ''}`);
  },
  alerts: (since?: string) =>
    req<AlertsDoc>(`/api/v1/alerts${since ? `?since=${encodeURIComponent(since)}` : ''}`),
  brief: (altitude: string, dept?: string, process?: string) => {
    const p = new URLSearchParams({ altitude });
    if (dept) p.set('dept', dept);
    if (process) p.set('process', process);
    return req<BriefPayload>(`/api/v1/brief?${p}`);
  },
  plugins: () => req<PluginsDoc>('/api/v1/plugins'),
  pluginPane: (pluginId: string, paneId: string) =>
    req<PluginPaneDoc>(
      `/api/v1/plugins/${encodeURIComponent(pluginId)}/panes/${encodeURIComponent(paneId)}`),
  session: () => req<SessionInfo>('/api/session'),
  act: async (action: string, params: Record<string, unknown>, sessionToken: string) => {
    const res = await fetch('/api/v1/act', {
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        'Content-Type': 'application/json',
        'X-Holon-Session': sessionToken
      },
      body: JSON.stringify({ action, ...params })
    });
    const body = await res.json().catch(() => null);
    if (!res.ok) {
      const err = (body as ApiErrorBody | null)?.error
        ?? { code: `http_${res.status}`, message: res.statusText };
      throw new ApiError(res.status, err);
    }
    return body as ActResult;
  }
};

export type { AlertItem };
