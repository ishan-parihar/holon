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
let stopped = false;
const listeners = new Map<string, Set<(data: unknown, raw?: MessageEvent) => void>>();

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
  connect() {
    if (es || stopped) return;
    es = new EventSource('/api/v1/events'); // JWT cookie rides same-origin
    es.onopen = () => connected.set(true);
    es.onerror = () => connected.set(false);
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
  },
  stop() {
    stopped = true;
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
