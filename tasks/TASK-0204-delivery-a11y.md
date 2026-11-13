# TASK-0204 — Доступность Delivery: клавиатура, метки, хит-зоны

**Spec:** — (находки аудита)
**Design:** `## Design` в задаче (standard)
**Status:** DONE 2026-11-13 — member !150 → batch, batch MR !151 →
develop `e628788`, develop #659 all-green, dev `:3073` healthy
**Level:** standard
**Source:** pilot frontend-developer 2026-11-11 (TASK-0199)
**Created:** 2026-11-11

## Goal

Сделать Delivery (список и канбан) доступным с клавиатуры и для скринридера,
не меняя визуальный язык и API.

## Findings

1. **High** — строки списка и карточки канбана открывают деталь только
   мышью: `TableCell onClick` без `tabIndex`/`onKeyDown`
   (`DeliveryPage.tsx:449,453,458`), `div role=listitem` + `onClick`
   (`BoardView.tsx:118-136`).
2. **Medium** — select-all/row-чекбоксы без `aria-label`/`aria-checked`,
   пустой `th` (`DeliveryPage.tsx:394-410,429-444`).
3. **Medium** — skeleton без `role=status`/`aria-busy` (`:359`), bulk-toolbar
   без `aria-live` (`:369-387`), поиск только с `placeholder`
   (`FilterBar.tsx:37`).
4. **Medium** — хит-зоны 28–32px: board-меню `h-7 w-7`
   (`BoardView.tsx:70`), фильтры и page-size `h-8`
   (`FilterBar.tsx:37,47`, `DataTablePagination.tsx:43`).
5. **Low** — хедер без `flex-wrap` (`DeliveryPage.tsx:101`) и loading-board
   с жёстким `grid-cols-4` (`BoardView.tsx:275`); таблица скроллится
   горизонтально без адаптивных колонок (`table.tsx:19`).

## Non-goals

- Не менять данные, API, роутинг и визуальный стиль.
- Не переписывать таблицу/канбан целиком.

## Design (standard, 2026-11-12)

**Current state (сверено с кодом 2026-11-12).**
`onKeyDown` в `DeliveryPage.tsx` и `BoardView.tsx` — **0**; `aria-label`
также 3+3; `role="status"` / `aria-live` / `aria-busy` отсутствуют в обоих
файлах; открытие задачи — `onClick` на `TableCell` (`DeliveryPage.tsx:
449,453,458`) и на `div` карточки (`BoardView.tsx:118-136`); меню карточки
— `h-7 w-7` (`BoardView.tsx:70`), `SelectTrigger` page-size — `h-8`
(`DataTablePagination.tsx:43`). Пагинация уже `min-h-[44px]`
(`DataTablePagination.tsx:57+`). Тесты: `DeliveryPage.test.tsx`,
`BoardView.test.tsx` существуют.

**Target.**

1. **Клавиатура (AC1).** В ячейке названия списка и в заголовке карточки
   появляется настоящий `<button type="button">` с
   `aria-label="Открыть задачу «…»"` и `onClick={() => onSelectTask(id)}`.
   Существующие мышиные `onClick` на строке/карточке остаются (та же
   функция, идемпотентна) — селекторы e2e не меняются.
2. **Чекбоксы (AC2).** `aria-label` у строкового чекбокса и у select-all
   в `th`; `th` получает `aria-label`; состояние нативно отражается как
   `checked` → доступно скринридеру.
3. **Live-регионы (AC3).** Skeleton обёртывается в `role="status"` +
   `aria-busy="true"`; панель bulk-действий — `aria-live="polite"` с
   количеством выбранных; у поля поиска появляется `aria-label`.
4. **Хит-зоны (AC4).** На мобиле (<640px) все pointer-цели ≥ 44×44;
   на десктопе минимум 24×24 (WCAG 2.2 SC 2.5.8 AA). Реализация:
   `h-7 w-7` → `min-h-[44px] min-w-[44px] sm:min-h-7 sm:min-w-7`;
   `h-8` фильтров/page-size → `min-h-11 sm:min-h-8`. Хедер получает
   `flex-wrap`, loading-board — `grid-cols-1 sm:grid-cols-2 lg:grid-cols-4`.
5. **Не делаем (зафиксировано).** Адаптивные колонки таблицы
   (`table.tsx:19`, Low) — отдельная задача: это меняет визуальный язык,
   что вне Non-goals.

**Закрытый open question (44px).** Обязателен на мобильном брейкпоинте
(44×44, WCAG 2.5.5/Apple), на десктопе — 24×24 (AA): сохраняет плотность
таблицы и закрывает критерий уровня AA. Пагинация уже 44px — не трогаем.

**AC ↔ tests (red → green).**

| AC | Тест |
|----|------|
| AC1 | vitest: `DeliveryPage` — фокус на кнопке названия, `Enter` → деталь открыта; `BoardView` — `Space` на кнопке карточки → открыта |
| AC2 | vitest: `getByLabelText("Выбрать задачу …")`, select-all доступен именем |
| AC3 | vitest: `role="status"` на skeleton, `aria-live`-регион панели bulk |
| AC4 | vitest: классы хит-зон (`min-h-[44px]`), `flex-wrap` хедера; source-check `grid-cols-1 sm:` |
| AC5 | весь `frontend` vitest + tsc зелёные; существующие селекторы не изменились |

**Risks:** двойной клик (строка + кнопка) — оба вызывают один и тот же
`onSelectTask(id)`, состояние идемпотентно; дублирование ARIA в строке —
кнопка несёт имя, строка остаётся `row`; слом e2e — селекторы не
меняются, существующие тесты обязаны пройти без правок.

## Acceptance Criteria

- **AC1.** Деталь задачи открывается с клавиатуры в списке и на доске
  (Tab → Enter/Space); e2e/юнит-тест подтверждает.
- **AC2.** Чекбоксы и select-all имеют доступные имена и состояние.
- **AC3.** Загрузка и bulk-действия объявляются скринридеру
  (`role=status`/`aria-live`).
- **AC4.** Интерактивные элементы ≥ 44×44 на мобиле; хедер переносится на
  узких экранах.
- **AC5.** Существующие тесты Delivery зелёные; визуальный стиль не изменён.

## Evidence (2026-11-12)

**Red — 8 failed / 0 passed** (все 8 AC-тестов падали до правок):

```text
× AC1 list: the row title is a focusable button opened with Enter
× AC1 board: the card title is a focusable button opened with Space
× AC2: select-all and row checkboxes expose name and state
× AC3: the task-loading skeleton announces busy state
× AC3: the bulk toolbar announces the selection count
× AC3: the search field has an accessible name
× AC4: pointer targets are 44px on mobile and the header wraps
× AC4: the loading board collapses to one column on mobile
```

**Green:**

```text
$ npx vitest run src/components/project/DeliveryA11y.test.tsx
Tests  9 passed (9)

$ npm test                       # весь фронтенд
Test Files  60 passed (60)
Tests       502 passed (502)      # было 493

$ npm run build                  # tsc -b + vite
BUILD_RC=0
```

**AC5 — регресс селекторов:** e2e-хелпер `openTaskSheet` кликает
`page.getByText(taskTitle)` — текст теперь находится внутри `<button>`,
клик попадает в тот же элемент; корневые e2e-спеки (`api/auth/health/
navigation`) Delivery не трогают. Полный набор 502 тестов без правок
существующих проверок.

**As-built (отклонения с rationale):**
- `aria-label` на английском (`Open task "…"`, `Select task "…"`,
  `Select all tasks`, `Loading tasks`) — по фактическому языку UI: все
  существующие `aria-label` в проекте английские (`First page`,
  `Move "…"`), русские лейблы разорвали бы единообразие.
- Нативный `<button>` дополнен явным `onKeyDown` (Enter/Space) с
  `preventDefault` — контракт проверяется юнит-тестом без новой
  зависимости (`user-event` в проекте нет), а `preventDefault` исключает
  двойное срабатывание от нативной активации.
- skeleton: `aria-label="Loading tasks"` вместо `sr-only`-спана — для
  `role=status` доступное имя берётся из `aria-label`, а не из текста
  узла.

## Design gate

- Level: standard
- Design: `## Design` выше
- Open questions: 0 — 44px закрыт решением (мобайл 44 / десктоп 24,
  WCAG 2.5.5 / 2.5.8); адаптивные колонки таблицы вынесены в отдельную
  задачу вне этого дизайна
- Approved: Dmitry 2026-11-12 — "Утверждаю TASK-0204."

## DoD

- [x] AC1–AC5 с evidence.
- [x] Design записан и утверждён до кода.
- [x] PROJECT_STATUS/CHANGELOG.
