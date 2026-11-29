<script setup lang="ts">
import { ref, computed, onMounted } from "vue";
import {
  Workflow,
  Map,
  BrainCircuit,
  ChartNoAxesColumnIncreasing,
  History,
  PanelLeft,
  ChevronRight,
  Activity,
  Radio,
  SlidersHorizontal,
  Pause,
  Play,
  RotateCcw,
  Timer,
  CarFront,
  Route,
  GitBranch,
  TriangleAlert,
  X,
  Network,
  MapPin,
} from "lucide-vue-next";
import CityMap from "./CityMap.vue";
import Chart from "./Chart.vue";
import Research from "./Research.vue";
import { useLab } from "./store";
import {
  formatNumber,
  junctionLabel,
  pageLabels,
  patternLabels,
  phaseLabel,
  statusLabel,
} from "./i18n";
const lab = useLab(),
  page = ref("Simulation"),
  selected = ref(0),
  configOpen = ref(false),
  navOpen = ref(false),
  busy = ref(false);
const nav = [
  { name: "Simulation", icon: Map },
  { name: "AI training", icon: BrainCircuit },
  { name: "Comparison", icon: ChartNoAxesColumnIncreasing },
  { name: "Experiment history", icon: History },
];
const active = computed(() => lab.state?.nodes[selected.value]);
const fmt = formatNumber;
const elapsed = computed(() => {
  const t = lab.state?.t ?? 0;
  return [Math.floor(t / 3600), Math.floor((t % 3600) / 60), t % 60]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
});
const cards = computed(() => [
  {
    name: "Среднее ожидание",
    value: fmt(lab.state?.metrics.wait, 1),
    unit: "с",
    icon: Timer,
  },
  {
    name: "Средняя очередь",
    value: fmt(lab.state?.metrics.queue, 1),
    unit: "авт.",
    icon: CarFront,
  },
  {
    name: "Пропускная способность",
    value: fmt(lab.state?.metrics.throughput),
    unit: "авт./ч",
    icon: Activity,
  },
  {
    name: "Завершённые маршруты",
    value: fmt(lab.state?.metrics.completion, 1),
    unit: "%",
    icon: Route,
  },
]);
const neighbors = ref(false),
  locals = ref<string[]>([]);
const form = ref({
  rows: 2,
  cols: 2,
  rate: 0.28,
  pattern: "peak",
  horizon: 240,
  seed: 101,
});
function openConfig() {
  if (lab.state) {
    const { rows, cols, rate, pattern, horizon } = lab.state.config;
    form.value = { rows, cols, rate, pattern, horizon, seed: lab.state.seed };
    neighbors.value = Boolean(lab.state.config.exchange_neighbors);
    locals.value = [...((lab.state.config.local_policies as string[]) ?? [])];
  }
  configOpen.value = true;
}
async function apply() {
  await lab.act(async () => {
    const { seed, ...config } = form.value;
    await lab.create(
      {
        ...config,
        exchange_neighbors: neighbors.value,
        local_policies: Array.from(
          { length: config.rows * config.cols },
          (_, i) => locals.value[i] ?? "adaptive",
        ),
      },
      seed,
    );
    selected.value = 0;
    configOpen.value = false;
  });
}
async function control(command: string, options: Record<string, unknown> = {}) {
  busy.value = true;
  await lab.act(() => lab.control(command, options));
  busy.value = false;
}
function go(name: string) {
  page.value = name;
  navOpen.value = false;
}
onMounted(() =>
  lab.act(async () => {
    await lab.refreshModels();
    await lab.create({}, 101, "adaptive", true);
  }),
);
</script>
<template>
  <div class="shell">
    <aside :class="{ open: navOpen }">
      <div class="brand">
        <span class="brandmark"><Workflow :size="23" /></span>NeuroSim
      </div>
      <div class="nav-group">РАБОЧЕЕ ПРОСТРАНСТВО</div>
      <nav>
        <button
          v-for="item in nav"
          :class="{ chosen: page === item.name }"
          @click="go(item.name)"
        >
          <component :is="item.icon" :size="18" />{{ pageLabels[item.name] }}
        </button>
      </nav>
      <div class="rail-bottom">
        <div class="labmark"><Network :size="19" /></div>
        <div><b>Исследовательское пространство</b><small>Локальное окружение</small></div>
      </div>
    </aside>
    <main>
      <header>
        <button
          class="mobile"
          title="Переключить навигацию"
          @click="navOpen = !navOpen"
        >
          <PanelLeft /></button
        ><span>Рабочее пространство</span><ChevronRight :size="14" /><b>{{
          pageLabels[page]
        }}</b>
        <div class="connection">
          <i class="dot" :class="{ mint: lab.online }"></i
          >{{ lab.online ? "Подключено" : "Подключение…" }}
        </div>
      </header>
      <div class="content">
        <div class="alert" v-if="lab.error" role="alert">
          {{ lab.error
          }}<button @click="lab.error = ''"><X :size="15" /></button>
        </div>
        <template v-if="page === 'Simulation'"
          ><div class="pagehead">
            <div>
              <div class="eyebrow"><span></span> ЛАБОРАТОРИЯ МОДЕЛИРОВАНИЯ</div>
              <h1>Моделирование дорожного движения</h1>
              <p>
                Наблюдайте за дорожным потоком и управляйте режимами светофоров
                в реальном времени.
              </p>
            </div>
            <button class="btn" @click="openConfig">
              <SlidersHorizontal />Настроить сценарий
            </button>
          </div>
          <div class="sim-grid">
            <section class="panel network">
              <div class="panel-head">
                <div class="heading-icon">
                  <Map :size="17" />
                  <h2>Обзор сети</h2>
                </div>
                <span
                  class="badge"
                  :class="{ live: lab.state?.status === 'running' }"
                  ><i class="dot"></i>{{ statusLabel(lab.state?.status) }}</span
                >
              </div>
              <CityMap
                :state="lab.state"
                :selected="selected"
                @select="selected = $event"
              />
              <div class="map-caption">
                <span><i class="dot mint"></i>Зелёный сигнал</span
                ><span><i class="dot amber"></i>Переходный</span
                ><span><i class="dot red"></i>Красный сигнал</span
                ><b
                  >сетка {{ lab.state?.rows ?? 2 }} ×
                  {{ lab.state?.cols ?? 2 }}</b
                >
              </div>
            </section>
            <section class="panel controls">
              <div class="panel-head">
                <div class="heading-icon">
                  <SlidersHorizontal :size="17" />
                  <h2>Управление моделированием</h2>
                </div>
              </div>
              <div class="control-body">
                <div class="time-label">
                  Время моделирования <Timer :size="15" />
                </div>
                <div class="clock">{{ elapsed }}</div>
                <div class="play-row">
                  <button
                    class="btn primary"
                    :disabled="
                      busy || !lab.state || lab.state.status === 'finished'
                    "
                    @click="
                      control(
                        lab.state?.status === 'running' ? 'pause' : 'start',
                      )
                    "
                  >
                    <Pause v-if="lab.state?.status === 'running'" /><Play
                      v-else
                    />{{
                      lab.state?.status === "running" ? "Пауза" : "Старт"
                    }}</button
                  ><button
                    class="btn"
                    :disabled="busy"
                    @click="control('reset')"
                  >
                    <RotateCcw />Сброс
                  </button>
                </div>
                <label>Скорость моделирования</label>
                <div class="segments">
                  <button
                    v-for="v in [1, 2, 4, 8]"
                    :class="{ on: lab.state?.speed === v }"
                    @click="control('speed', { speed: v })"
                  >
                    {{ v }}×
                  </button>
                </div>
                <label for="controller">Контролёр сигналов</label
                ><select
                  id="controller"
                  :value="lab.state?.controller"
                  @change="
                    control('controller', {
                      controller: ($event.target as HTMLSelectElement).value,
                    })
                  "
                >
                  <option
                    v-for="k in [
                      'fixed',
                      'adaptive',
                      'multi',
                      ...lab.models.map((m) => m.id),
                    ]"
                    :value="k"
                  >
                    {{ lab.label(k) }}
                  </option>
                </select>
                <button
                  class="incident"
                  @click="
                    control('incident', {
                      node: selected,
                      side: 0,
                      duration: 15,
                    })
                  "
                >
                  <TriangleAlert :size="15" />Создать инцидент на
                  {{ junctionLabel(selected) }}
                </button>
              </div>
            </section>
          </div>
          <div class="section-title">
            <h2>Показатели эффективности</h2>
            <span><Radio :size="14" /> Средние значения за сеанс</span>
          </div>
          <div class="metrics">
            <div class="panel metric" v-for="c in cards">
              <div>{{ c.name }}<component :is="c.icon" :size="17" /></div>
              <strong
                >{{ c.value }} <small>{{ c.unit }}</small></strong
              >
            </div>
          </div>
          <div class="sim-grid lower">
            <section class="panel">
              <div class="panel-head">
                <div class="heading-icon">
                  <Activity :size="17" />
                  <h2>Длина очереди</h2>
                </div>
                <small>Автомобили · по секундам моделирования</small>
              </div>
              <Chart
                :labels="lab.points.map((p) => p[0] + ' с')"
                :values="lab.points.map((p) => p[1])"
              />
            </section>
            <section class="panel">
              <div class="panel-head">
                <div class="heading-icon">
                  <MapPin :size="17" />
                  <h2>Инспектор перекрёстка</h2>
                </div>
              </div>
              <div class="inspector" v-if="active">
                <label
                  >Перекрёсток<select v-model="selected">
                    <option v-for="n in lab.state?.nodes" :value="n.id">
                      {{ junctionLabel(n.id) }}
                    </option>
                  </select></label
                >
                <div>
                  Фаза сигнала
                  <b>{{ phaseLabel(active.yellow, active.phase) }}</b>
                </div>
                <div>
                  Запрошенная фаза
                  <b>{{ active.action ? "Запад—восток" : "Север—юг" }}</b>
                </div>
                <div>
                  Очередь С / В / Ю / З <b>{{ active.queues.join(" / ") }}</b>
                </div>
              </div>
            </section>
          </div> </template
        ><Research
          v-else
          :key="page"
          :page="page"
          @simulate="
            go('Simulation');
            selected = 0;
          "
        />
      </div>
    </main>
    <div v-if="configOpen" class="overlay" @click.self="configOpen = false">
      <form class="dialog panel" @submit.prevent="apply">
        <div class="panel-head">
          <h2>Настройка сценария</h2>
          <button type="button" title="Закрыть" @click="configOpen = false">
            <X />
          </button>
        </div>
        <div class="form-grid">
          <label
            >Строки сетки<input
              type="number"
              v-model.number="form.rows"
              min="1"
              max="4"
              required /></label
          ><label
            >Столбцы сетки<input
              type="number"
              v-model.number="form.cols"
              min="1"
              max="4"
              required /></label
          ><label
            >Вероятность прибытия<input
              type="number"
              v-model.number="form.rate"
              min="0"
              max="1"
              step=".01"
              required /></label
          ><label
            >Характер спроса<select v-model="form.pattern">
              <option value="peak">{{ patternLabels.peak }}</option>
              <option value="off-peak">{{ patternLabels["off-peak"] }}</option>
              <option value="uniform">{{ patternLabels.uniform }}</option>
            </select></label
          ><label
            >Горизонт (секунды)<input
              type="number"
              v-model.number="form.horizon"
              min="1"
              max="3600"
              required /></label
          ><label
            >Случайное зерно<input
              type="number"
              v-model.number="form.seed"
              min="0"
              max="2147483647"
              required
          /></label>
        </div>
        <details class="local-settings">
          <summary>Локальные политики агентов</summary>
          <label class="neighbor-check"
            ><input type="checkbox" v-model="neighbors" /> Обмен загруженностью
            соседних перекрёстков</label
          >
          <div class="form-grid">
            <label
              v-for="i in Math.min(16, Math.max(0, form.rows * form.cols || 0))"
              >Перекрёсток {{ i
              }}<select
                :value="locals[i - 1] ?? 'adaptive'"
                @change="
                  locals[i - 1] = ($event.target as HTMLSelectElement).value
                "
              >
                <option value="adaptive">Давление очереди</option>
                <option value="fixed">Фиксированный режим</option>
                <option value="oldest">Наибольшее ожидание</option>
              </select></label
            >
          </div>
        </details>
        <div class="dialog-foot">
          <button class="btn primary">Загрузить сценарий</button>
        </div>
      </form>
    </div>
  </div>
</template>
