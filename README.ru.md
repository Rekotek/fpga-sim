# FPGA SIM

[English version](README.md)

Веб-симулятор проектов на Verilog для плат Sipeed Tang Nano 20K и Tang Nano 9K. Сборка идёт на сервере
(Verilator → WebAssembly), счёт — в браузере.

- Техническое задание: `docs/tz-v1.md`. Видение и архитектура: `docs/vision.md`.
- Где работа сейчас: первый раздел `docs/progress.md`. Принятые решения: `docs/decisions.md`.
- Правила для агентов: `CLAUDE.md`.

## Папки

| Папка | Что в ней |
|---|---|
| `spec/` | Схемы форматов (проект, плата, деталь, протокол), образцы в `spec/tests/` |
| `boards/`, `parts/` | Файлы плат и описания деталей |
| `core/` | Среда исполнения и детали, C++20 |
| `server/` | Сервер сборки, Python 3.12, и образ сборки |
| `web/` | Интерфейс: TypeScript, React, Tailwind, компоненты shadcn |
| `examples/` | Примеры проектов с ожиданиями `expect.json` |
| `tools/` | Замер (`bench/`), проверка форматов (`spec/`), примеры в обычной сборке (`native/`) и в Node (`headless/`), локальный сервер (`dev/`) |
| `deploy/` | Выкладка сервера сборки на VPS; порядок — `docs/deploy-server.md` |
| `e2e/` | Сквозные тесты (Playwright) |
| `agentic/` | Сеть агентов лаборатории и действия сайта (`make agentic`) |
| `third_party/` | Чужой код: навык agentify-website и его среда исполнения |

## Проверка

`make check` — стиль, форматы и все тесты. По частям: `make test-core` (ядро), `make test-server`
(сервер сборки), `make test-examples` (примеры через локальный сервер, ядро в Node), `make test-web`
(интерфейс), `make e2e` (сквозные тесты в Chromium на локальном стенде). `make dev` — сервер сборки
на `localhost:8080` и интерфейс на `localhost:5173`; ключ разработки лежит в `.fpgasim/dev/key`.
Нужны Node, `uv` и Docker; Verilator и Emscripten на машину
не ставятся, они есть в образах (`make image`).

Приложение открыто по адресу `https://fpga-sim.scriptorium.cc`, в том числе без входа (статика, выкладка — `make deploy-web`,
порядок — `docs/deploy-web.md`). Сервер сборки работает на `https://fpga-build.scriptorium.cc`
(выкладка — `make deploy-server`, порядок — `docs/deploy-server.md`). Приёмочные тесты против
рабочих адресов — `make e2e-prod`. Итог версии 1 — `docs/v1-report.md`.

## Поддержка

FPGA SIM бесплатный и открытый. Если он помогает вам или вашим ученикам, можно
[стать спонсором на GitHub](https://github.com/sponsors/Rekotek): деньги идут на сервер сборки,
новые платы и оплату ИИ-помощника.

## Товарные знаки

FPGA SIM — независимый открытый проект сообщества, а не официальный продукт Sipeed. Sipeed и Tang Nano — товарные знаки
Shenzhen Sipeed Technology Co., Ltd. Sipeed благодарна сообществу открытого ПО и рада, что платы Tang Nano используют
в обучении.

Рисунки плат наши собственные. Расположение деталей на них повторяет фотографии со страниц плат в
[Sipeed Wiki](https://wiki.sipeed.com).

## Лицензия

MIT, см. `LICENSE`. Уроки курса в `examples/lessons/` — того же автора, под той же лицензией.

Каталог `third_party/agentic-web/` — не наш: это копия навыка `agentify-website` и его браузерного runtime из
[cognizant-ai-labs/agentic-web](https://github.com/cognizant-ai-labs/agentic-web), под Apache-2.0
(`third_party/agentic-web/LICENSE`, `third_party/agentic-web/runtime/LICENSE.txt`). Несколько изменённых нами строк
перечислены в `third_party/agentic-web/UPSTREAM.md`.
