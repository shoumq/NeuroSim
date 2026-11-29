<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import {
  FlaskConical,
  Play,
  Download,
  History,
  Archive,
  RefreshCw,
} from "lucide-vue-next";
import {
  api,
  stream,
  useLab,
  type Run,
  type Result,
  type Metrics,
} from "./store";
import { lossLabels, pageLabels, statusLabel } from "./i18n";
import Chart from "./Chart.vue";
const props = defineProps<{ page: string }>(),
  emit = defineEmits<{ simulate: [] }>(),
  lab = useLab();
const training = props.page === "AI training",
  history = props.page === "Experiment history",
  kind = training ? "training" : "experiments";
const runs = ref<Run[]>([]),
  selected = ref<Run>(),
  pending = ref(false),
  algorithm = ref("ppo"),
  steps = ref(4096),
  seed = ref(7),
  seeds = ref("101, 103, 105"),
  policies = ref(["fixed", "adaptive"]),
  metric = ref<keyof Metrics>("wait");
const names: Record<keyof Metrics, string> = {
  wait: "Среднее ожидание (с)",
  queue: "Средняя очередь (авт.)",
  throughput: "Пропускная способность (авт./ч)",
  travel: "Время поездки (с)",
  completion: "Завершённые маршруты (%)",
  changes: "Переключения сигналов",
};
const lossLabel = (key: string) => lossLabels[key] ?? key;
const available = computed(() => [
  "fixed",
  "adaptive",
  "multi",
  ...lab.models
    .filter(
      (m) =>
        m.config.rows === (lab.state?.rows ?? 2) &&
        m.config.cols === (lab.state?.cols ?? 2),
    )
    .map((m) => m.id),
]);
const result = computed(() => selected.value?.result),
  stats = computed(
    () => result.value?.summary?.filter((x) => x.metric === metric.value) ?? [],
  );
const replaySeed = ref(101),
  replayPolicy = ref("fixed");
let stop: (() => void) | undefined,
  alive = true;
async function load() {
  const data = await api<Run[]>(kind);
  if (alive) runs.value = data;
}
function choose(r: Run) {
  stop?.();
  selected.value = r;
  replaySeed.value = r.config.seeds?.[0] ?? 101;
  replayPolicy.value = r.config.controllers?.[0] ?? "fixed";
  if (r.result.status === "running")
    stop = stream<Result>(kind + "/" + r.id, (data) => {
      if (selected.value?.id !== r.id) return;
      selected.value = { ...r, result: data };
      if (data.status !== "running") {
        stop?.();
        void lab.act(async () => {
          await load();
          await lab.refreshModels();
        });
      }
    });
}
async function launch(replay = false) {
  pending.value = true;
  await lab.act(async () => {
    const cfg = lab.state?.config ?? {};
    const body = training
      ? {
          algorithm: algorithm.value,
          steps: steps.value,
          seed: seed.value,
          config: cfg,
        }
      : {
          controllers: policies.value,
          seeds: seeds.value.split(",").map((s) => Number(s.trim())),
          config: cfg,
        };
    const path = replay ? kind + "/" + selected.value!.id + "/replay" : kind;
    const r = await api<{ id: string }>(path, replay ? {} : body);
    await load();
    const run = await api<Run>(kind + "/" + r.id);
    if (alive) choose(run);
  });
  pending.value = false;
}
async function inspect() {
  await lab.act(async () => {
    await lab.create(
      selected.value?.config.config,
      replaySeed.value,
      replayPolicy.value,
    );
    emit("simulate");
  });
}
onMounted(() =>
  lab.act(async () => {
    await Promise.all([load(), lab.refreshModels()]);
    if (alive && runs.value[0]) choose(runs.value[0]);
  }),
);
onUnmounted(() => {
  alive = false;
  stop?.();
});
</script>
<template>
  <div class="pagehead">
    <div>
      <div class="eyebrow"><span></span> ИССЛЕДОВАТЕЛЬСКОЕ ПРОСТРАНСТВО</div>
      <h1>{{ pageLabels[page] }}</h1>
      <p>
        {{
          training
            ? "Обучайте политики управления светофорами на активном сценарии."
            : history
              ? "Просматривайте сохранённые конфигурации и повторяйте оценки."
              : "Сравнивайте контролёры на одинаковых независимых сценариях движения."
        }}
      </p>
    </div>
  </div>
  <div class="research-grid">
    <section class="panel">
      <div class="panel-head">
        <div class="heading-icon">
          <component :is="history ? History : FlaskConical" :size="17" />
          <h2>
            {{
              history
                ? "Сохранённые эксперименты"
                : training
                  ? "Конфигурация обучения"
                  : "Настройка оценки"
            }}
          </h2>
        </div>
      </div>
      <div v-if="history" class="run-list">
        <button
          v-for="r in runs"
          @click="choose(r)"
          :class="{ active: selected?.id === r.id }"
        >
          <b>Эксперимент {{ r.id.slice(0, 7) }}</b
          ><small
            >{{ new Date(r.created).toLocaleString() }} ·
            {{ statusLabel(r.result.status) }}</small
          >
        </button>
        <p v-if="!runs.length" class="empty">
          Запустите сравнение, чтобы сохранить эксперимент.
        </p>
      </div>
      <form v-else class="research-form" @submit.prevent="launch()">
        <template v-if="training"
          ><label
            >Алгоритм<select v-model="algorithm">
              <option value="ppo">PPO</option>
              <option value="dqn">DQN</option>
            </select></label
          ><label
            >Шаги обучения<input
              required
              type="number"
              min="64"
              max="1000000"
              step="32"
              v-model.number="steps" /></label
          ><label
            >Зерно обучения<input
              required
              type="number"
              min="0"
              max="2147483647"
              v-model.number="seed" /></label></template
        ><template v-else
          ><label>Контролёры</label
          ><label class="check" v-for="p in available"
            ><input type="checkbox" v-model="policies" :value="p" />{{
              lab.label(p)
            }}</label
          ><label>Независимые зёрна<input required v-model="seeds" /></label
          ><small
            >Используйте хотя бы два разных положительных нечётных числа.</small
          ></template
        ><button
          class="btn primary"
          :disabled="pending || (!training && !policies.length)"
        >
          <Play />{{ training ? "Начать обучение" : "Запустить сравнение" }}
        </button>
      </form>
    </section>
    <section class="panel">
      <div class="panel-head">
        <div class="heading-icon">
          <Archive :size="17" />
          <h2>{{ training ? "Мониторинг обучения" : "Результаты оценки" }}</h2>
        </div>
        <span class="badge" v-if="result">{{ statusLabel(result.status) }}</span>
      </div>
      <div v-if="!selected" class="empty">
        <component :is="training ? FlaskConical : Archive" :size="28" />
        <h3>
          {{ training ? "Обучение ещё не запускалось" : "Оценка не выбрана" }}
        </h3>
        <p>
          {{
            training
              ? "Запустите обучение, чтобы увидеть доходность эпизодов и показатели оптимизатора."
              : "Завершённые сравнения содержат результаты по каждому зерну и доверительные интервалы."
          }}
        </p>
      </div>
      <div v-else class="results">
        <label v-if="!history"
          >Запуск<select
            :value="selected.id"
            @change="
              choose(
                runs.find(
                  (r) => r.id === ($event.target as HTMLSelectElement).value,
                )!,
              )
            "
          >
            <option v-for="r in runs" :value="r.id">
              {{ new Date(r.created).toLocaleString() }} ·
              {{ r.id.slice(0, 7) }}
            </option>
          </select></label
        >
        <p v-if="result?.error" class="alert">{{ result.error }}</p>
        <template v-if="training"
          ><div class="section-title">
            <h2>Прогресс {{ selected.config.algorithm?.toUpperCase() }}</h2>
            <span
              >{{ result?.steps ?? 0 }} /
              {{ result?.target ?? selected.config.steps }} шагов</span
            >
          </div>
          <progress
            :value="result?.steps ?? 0"
            :max="result?.target ?? selected.config.steps"
          ></progress>
          <h3>Доходность эпизодов</h3>
          <Chart
            v-if="result?.episodes?.length"
            :values="result.episodes.map((e) => e.reward)"
            :labels="result.episodes.map((_, i) => String(i + 1))"
          />
          <p v-else>Ожидание завершённого эпизода.</p>
          <div v-for="(v, k) in result?.losses" class="statline">
            {{ lossLabel(String(k)) }}<b>{{ v.toPrecision(5) }}</b>
          </div>
          <h3>Контрольные точки</h3>
          <div v-for="k in result?.checkpoints" class="statline">
            {{ lab.label(k) }}<code>{{ k.slice(0, 8) }}</code>
          </div>
          <p v-if="!result?.checkpoints?.length">
            Контрольные точки пока не сохранены.
          </p> </template
        ><template v-else-if="result?.summary"
          ><label
            >Метрика<select v-model="metric">
              <option v-for="(name, k) in names" :value="k">{{ name }}</option>
            </select></label
          ><Chart
            bars
            :values="stats.map((s) => s.mean)"
            :labels="stats.map((s) => lab.label(s.controller))"
          />
          <div class="scroll">
            <table>
              <thead>
                <tr>
                  <th>Контролёр</th>
                  <th>Среднее</th>
                  <th>СКО</th>
                  <th>95% ДИ</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="s in stats">
                  <td>{{ lab.label(s.controller) }}</td>
                  <td>{{ s.mean.toFixed(2) }}</td>
                  <td>{{ s.std.toFixed(2) }}</td>
                  <td>{{ s.low.toFixed(2) }} – {{ s.high.toFixed(2) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <a class="btn" :href="'/api/experiments/' + selected.id + '/csv'"
            ><Download />Экспорт CSV</a
          >
        </template>
        <p v-else-if="result?.status === 'running'">
          Завершено {{ result.finished ?? 0 }} прогонов сценария.
        </p>
        <button
          class="btn"
          v-if="result?.status === 'running'"
          @click="lab.act(() => api(kind + '/' + selected!.id + '/cancel', {}))"
        >
          Отменить запуск
        </button>
        <template v-if="history"
          ><h3>Повторное воспроизведение эксперимента</h3>
          <p>Записано {{ new Date(selected.created).toLocaleString() }}</p>
          <details>
            <summary>Сохранённая конфигурация</summary>
            <pre>{{ JSON.stringify(selected.config, null, 2) }}</pre>
          </details>
          <div class="form-grid">
            <label
              >Зерно<select v-model="replaySeed">
                <option v-for="s in selected.config.seeds">{{ s }}</option>
              </select></label
            ><label
              >Контролёр<select v-model="replayPolicy">
                <option v-for="k in selected.config.controllers" :value="k">
                  {{ lab.label(k) }}
                </option>
              </select></label
            >
          </div>
          <div class="play-row">
            <button class="btn" @click="inspect"><Play />Открыть моделирование</button
            ><button class="btn" @click="launch(true)" :disabled="pending">
              <RefreshCw />Повторить оценку
            </button>
          </div></template
        >
      </div>
    </section>
  </div>
</template>
