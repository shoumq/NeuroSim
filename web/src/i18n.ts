// User-facing labels. Internal identifiers stay in English so API contracts keep working.
export const pageLabels: Record<string, string> = {
  Simulation: "Моделирование",
  "AI training": "Обучение ИИ",
  Comparison: "Сравнение",
  "Experiment history": "История экспериментов",
};

export const statusLabels: Record<string, string> = {
  running: "выполняется",
  paused: "пауза",
  finished: "завершено",
  loading: "загрузка",
  queued: "в очереди",
  cancelled: "отменено",
  failed: "ошибка",
};
export const statusLabel = (status?: string) =>
  status ? (statusLabels[status] ?? status) : "—";

export const patternLabels: Record<string, string> = {
  peak: "Пиковая",
  "off-peak": "Внепиковая",
  uniform: "Равномерная",
};

export const phaseLabel = (yellow: number, phase: number) =>
  yellow ? "Жёлтый" : phase ? "Запад—восток" : "Север—юг";

export const junctionLabel = (id: number) =>
  "П-" + String(id + 1).padStart(2, "0");

export const metricLabels: Record<string, string> = {
  wait: "Среднее ожидание (с)",
  queue: "Средняя очередь (авт.)",
  throughput: "Пропускная способность (авт./ч)",
  travel: "Время поездки (с)",
  completion: "Завершённые маршруты (%)",
  changes: "Переключения сигналов",
};

export const lossLabels: Record<string, string> = {
  "train/policy_loss": "Потери политики",
  "train/value_loss": "Потери ценности",
  "train/entropy_loss": "Потери энтропии",
};

export const errorLabels: Record<string, string> = {
  "Simulation expired or missing": "Моделирование истекло или не найдено",
  "Session limit reached": "Достигнут лимит сеансов",
  "Reset the finished scenario first": "Сначала сбросьте завершённый сценарий",
  "Both worker slots are busy": "Оба слота обработчика заняты",
  "Training already running": "Обучение уже выполняется",
  "Worker job unavailable": "Задача обработчика недоступна",
  "Job is active": "Задача активна",
};
export const errorLabel = (message: string) => errorLabels[message] ?? message;

export const formatNumber = (value?: number, digits = 0) =>
  (value ?? 0).toLocaleString("ru-RU", {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  });
