import { defineStore } from "pinia";
import { ref } from "vue";
import { errorLabel } from "./i18n";

export type Metrics = Record<
  "wait" | "queue" | "throughput" | "travel" | "completion" | "changes",
  number
>;
export interface Config {
  rows: number;
  cols: number;
  horizon: number;
  rate: number;
  pattern: string;
  [key: string]: unknown;
}
export interface NodeState {
  id: number;
  queues: number[];
  phase: number;
  yellow: number;
  action: number;
  age: number;
}
export interface State {
  id: string;
  config: Config;
  controller: string;
  seed: number;
  speed: number;
  status: string;
  t: number;
  horizon: number;
  rows: number;
  cols: number;
  generated: number;
  completed: number;
  metrics: Metrics;
  nodes: NodeState[];
  vehicles: { id: number; node: number; side: number; progress: number }[];
  incidents: { node: number; side: number; until: number }[];
}
export interface Model {
  id: string;
  algorithm: string;
  steps: number;
  seed: number;
  config: Config;
}
export interface Result {
  status: string;
  steps?: number;
  target?: number;
  error?: string;
  episodes?: { step: number; reward: number; length: number }[];
  losses?: Record<string, number>;
  checkpoints?: string[];
  summary?: {
    controller: string;
    metric: keyof Metrics;
    mean: number;
    std: number;
    low: number;
    high: number;
  }[];
  finished?: number;
}
export interface Run {
  id: string;
  kind: string;
  created: string;
  config: {
    config?: Config;
    controllers?: string[];
    seeds?: number[];
    algorithm?: string;
    seed?: number;
    steps?: number;
  };
  result: Result;
}
export async function api<T>(
  path: string,
  body?: unknown,
  method?: string,
): Promise<T> {
  const r = await fetch("/api/" + path, {
    method: method ?? (body === undefined ? "GET" : "POST"),
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await r.json();
  if (!r.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : JSON.stringify(data.detail ?? data),
    );
  return data;
}
export function stream<T>(
  path: string,
  update: (v: T) => void,
  connection?: (s: boolean) => void,
) {
  let socket: WebSocket | undefined,
    closed = false,
    timer: number;
  function connect() {
    socket = new WebSocket(
      (location.protocol === "https:" ? "wss://" : "ws://") +
        location.host +
        "/ws/" +
        path,
    );
    socket.onopen = () => connection?.(true);
    socket.onmessage = (e) => update(JSON.parse(e.data));
    socket.onclose = () => {
      connection?.(false);
      if (!closed) timer = window.setTimeout(connect, 1500);
    };
  }
  connect();
  return () => {
    closed = true;
    clearTimeout(timer);
    if (socket) {
      socket.onclose = null;
      socket.close();
    }
  };
}
export const useLab = defineStore("lab", () => {
  const state = ref<State>(),
    models = ref<Model[]>([]),
    online = ref(false),
    error = ref(""),
    points = ref<[number, number][]>([]);
  let stop: undefined | (() => void);
  function receive(v: State) {
    state.value = v;
    if (points.value.at(-1)?.[0] !== v.t)
      points.value = [
        ...points.value.slice(-119),
        [
          v.t,
          v.nodes.reduce((s, n) => s + n.queues.reduce((a, b) => a + b, 0), 0),
        ],
      ];
  }
  async function create(
    config: Partial<Config> = {},
    seed = 101,
    controller = "adaptive",
    start = false,
  ) {
    const next = await api<State>("simulations", { config, seed, controller });
    const old = state.value?.id;
    stop?.();
    points.value = [];
    receive(next);
    stop = stream<State>(
      "simulations/" + next.id,
      receive,
      (v) => (online.value = v),
    );
    if (old) await api("simulations/" + old, undefined, "DELETE");
    if (start) await control("start");
  }
  async function control(
    command: string,
    options: Record<string, unknown> = {},
  ) {
    if (!state.value) return;
    const v = await api<State>("simulations/" + state.value.id + "/control", {
      command,
      ...options,
    });
    if (command === "reset") points.value = [];
    receive(v);
  }
  async function refreshModels() {
    models.value = await api<Model[]>("models");
  }
  async function act(fn: () => Promise<unknown>) {
    error.value = "";
    try {
      await fn();
    } catch (e) {
      error.value = errorLabel((e as Error).message);
    }
  }
  function label(key: string) {
    const m = models.value.find((x) => x.id === key);
    return m
      ? m.algorithm.toUpperCase() +
          " · " +
          m.steps +
          " шагов · " +
          m.id.slice(0, 5)
      : ({
          fixed: "Фиксированный режим",
          adaptive: "Адаптивные правила",
          multi: "Локальные агенты",
        }[key] ?? key);
  }
  return {
    state,
    models,
    online,
    error,
    points,
    create,
    control,
    refreshModels,
    act,
    label,
  };
});
