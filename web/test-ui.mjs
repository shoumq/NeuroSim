import assert from "node:assert/strict";
import { chromium } from "playwright-core";

const browser = await chromium.launch({
  executablePath: process.env.CHROME_BIN,
  channel: process.env.CHROME_BIN ? undefined : "chrome",
  headless: true,
});
try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 960 },
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(process.env.NEUROSIM_URL ?? "http://127.0.0.1:8765");
  await page.getByText("Подключено", { exact: true }).waitFor();
  await page.getByRole("button", { name: "Пауза", exact: true }).click();
  await page.getByRole("button", { name: "Сброс", exact: true }).click();
  await page.getByText("00:00:00", { exact: true }).waitFor();
  await page.getByRole("button", { name: "8×", exact: true }).click();
  await page.getByRole("button", { name: "Старт", exact: true }).click();
  await page.waitForFunction(
    () => document.querySelector(".clock").textContent > "00:00:09",
  );
  await page
    .getByRole("button", { name: "Создать инцидент", exact: false })
    .click();
  await page.getByRole("button", { name: "Пауза", exact: true }).click();
  if (process.env.SCREENSHOT)
    await page.screenshot({ path: process.env.SCREENSHOT });
  await page.getByRole("button", { name: "Настроить сценарий" }).click();
  await page.getByLabel("Строки сетки").fill("3");
  await page.getByRole("button", { name: "Загрузить сценарий" }).click();
  await page.getByText("сетка 3 × 2").waitFor();
  await page.getByRole("button", { name: "Обучение ИИ", exact: true }).click();
  await page.getByRole("heading", { name: "Мониторинг обучения" }).waitFor();
  await page.getByRole("button", { name: "Сравнение", exact: true }).click();
  await page.getByRole("button", { name: "Запустить сравнение" }).click();
  await page.getByRole("link", { name: "Экспорт CSV" }).waitFor();
  await page
    .getByRole("button", { name: "История экспериментов", exact: true })
    .click();
  await page.getByRole("button", { name: "Открыть моделирование" }).click();
  await page
    .getByRole("heading", { name: "Моделирование дорожного движения" })
    .waitFor();
  assert.deepEqual(errors, []);
  console.log(
    "Проверены управление моделированием, поток часов, настройка сценария, навигация по исследованиям, оценка и повтор.",
  );
} finally {
  await browser.close();
}
