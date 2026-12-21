import { writable } from 'svelte/store';
import type { AlertItem } from './types';

/**
 * Live bus store. One EventSource per app instance; auto-reconnects with
 * Last-Event-ID resume (the server replays missed alerts or emits `resync`).
 * Typed events invalidate exactly the views that changed — pages subscribe
 * via `bus.on(name, cb)` instead of refetching the whole estate every tick.
 * Plain `.ts` (no runes): reactivity flows through the exported stores.
 */

export type SseEventName =
  | 'hello' | 'resync' | 'pulse' | 'alert' | 'run' | 'approval'
  | 'objective' | 'contract' | 'guardrail_breach' | 'evolution';

export const connected = writable(false);
export const alertsStore = writable<AlertItem[]>([]);
export const toastsStore = writable<{ id: string; item: AlertItem }[]>([]);
export const pulseStore = writable<Record<string, unknown> | null>(null);
export const runCountsStore = writable<Record<string, number>>({});

const ALERT_EVENTS = new Set<SseEventName>([
  'alert', 'approval', 'objective', 'contract', 'guardrail_breach', 'evolution'
]);
const ALL_EVENTS: SseEventName[] = [
  'hello', 'resync', 'pulse', 'alert', 'run', 'approval', 'objective',
  'contract', 'guardrail_breach', 'evolution'
];

let alerts: AlertItem[] = [];
let toasts: { id: string; item: AlertItem }[] = [];
let es: EventSource | null = null;
let connecting = false;
const listeners = new Map<string, Set<(data: unknown, raw?: MessageEvent) => void>>();

/**
 * Tri-state auth verdict from `/api/auth/status` — the ONLY endpoint EventSource
 * may rely on, because it cannot set headers. `yes` = open the stream, `no` =
 * the server definitively says unauthenticated (close + show LoginGate),
 * `unknown` = transient failure (keep whatever the browser's retry does).
 */
export type AuthVerdict = 'yes' | 'no' | 'unknown';

export async function authVerdict(): Promise<AuthVerdict> {
  try {
    const res = await fetch('/api/auth/status', { credentials: 'same-origin' });
    if (!res.ok) {
      // 503 = lockscreen required but no password configured: definitively no.
      // 5xx/429 = transient: don't punish a live session for a blip.
      return res.status === 503 || res.status === 401 || res.status === 403
        ? 'no' : 'unknown';
    }
    const doc = await res.json().catch(() => null);
    if (!doc || typeof doc !== 'object') return 'unknown';
    const d = doc as { authenticated?: boolean; lockscreen?: boolean };
    // lockscreen off ⇒ the origin gate already vouches for this client.
    if (d.lockscreen === false) return 'yes';
    return d.authenticated === true ? 'yes' : 'no';
  } catch {
    return 'unknown';
  }
}

function emit(name: string, data: unknown, raw?: MessageEvent) {
  for (const cb of listeners.get(name) ?? []) cb(data, raw);
  for (const cb of listeners.get('*') ?? []) cb({ name, data }, raw);
}

function upsertAlert(item: AlertItem) {
  const i = alerts.findIndex((a) => a.id === item.id);
  if (i >= 0) alerts[i] = item;
  else alerts = [item, ...alerts].slice(0, 200);
  toasts = [{ id: item.id, item }, ...toasts].slice(0, 5);
  alertsStore.set(alerts);
  toastsStore.set(toasts);
  setTimeout(() => {
    toasts = toasts.filter((t) => t.id !== item.id);
    toastsStore.set(toasts);
  }, 12000);
}

export const bus = {
  async connect() {
    if (es || connecting) return;
    connecting = true;
    try {
      // Never open EventSource before the session is proven: pre-auth the
      // endpoint answers 403 and the browser retries it forever (console noise
      // + a permanently "reconnecting" pill on the login screen).
      if ((await authVerdict()) !== 'yes') {
        connected.set(false);
        return;
      }
      if (es) return; // a concurrent connect() won the race
      es = new EventSource('/api/v1/events'); // JWT cookie rides same-origin
      es.onopen = () => connected.set(true);
      es.onerror = () => {
        connected.set(false);
        // If the stream died because the session did, close it and surface the
        // login gate instead of letting EventSource retry a dead credential.
        void authVerdict().then((v) => {
          if (v === 'no' && es) {
            es.close();
            es = null;
            window.dispatchEvent(new CustomEvent('holon:unauth'));
          }
        });
      };
      for (const name of ALL_EVENTS) {
        es.addEventListener(name, (ev: MessageEvent) => {
          let data: unknown = null;
          try { data = JSON.parse(ev.data); } catch { data = ev.data; }
          if (name === 'hello' || name === 'resync') {
            emit(name, data, ev);
            return;
          }
          if (ALERT_EVENTS.has(name as SseEventName)
              && data && typeof data === 'object' && 'id' in (data as object)) {
            upsertAlert(data as AlertItem);
          }
          if (name === 'run' && data && typeof data === 'object') {
            const d = data as { scope?: string; runs?: number };
            if (d.scope) {
              runCountsStore.update((m) => ({ ...m, [d.scope!]: d.runs ?? 0 }));
            }
          }
          if (name === 'pulse' && data && typeof data === 'object') {
            pulseStore.set(data as Record<string, unknown>);
          }
          emit(name, data, ev);
        });
      }
    } finally {
      connecting = false;
    }
  },
  stop() {
    // Close only — connect() re-arms after re-login (the old `stopped` latch
    // meant a logout→login cycle never reopened the stream).
    es?.close();
    es = null;
    connected.set(false);
  },
  on(name: SseEventName | '*', cb: (data: unknown, raw?: MessageEvent) => void): () => void {
    if (!listeners.has(name)) listeners.set(name, new Set());
    listeners.get(name)!.add(cb);
    return () => { listeners.get(name)?.delete(cb); };
  },
  dismissToast(id: string) {
    toasts = toasts.filter((t) => t.id !== id);
    toastsStore.set(toasts);
  }
};
