# TASK-0204 — Доступность Delivery: клавиатура, метки, хит-зоны

**Spec:** — (находки аудита)
**Design:** `## Design` в задаче (standard)
**Status:** design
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

## Design (заполнить при старте)

- Семантика открытия задачи: `button`-элемент строки/карточки или
  `tabIndex=0` + `role=button` + Enter/Space; e2e-селекторы сохранить.
- Чекбоксы: `aria-label` на каждой строке, `aria-checked` для select-all.
- Skeleton/панель: `role=status`, `aria-live=polite`, `aria-busy`.
- Хит-зоны: минимум 44×44 на мобиле без роста плотности на десктопе.
- Тесты: vitest на клавиатурное открытие, a11y-проверки для чекбоксов и
  live-region; e2e — существующие сценарии доски/списка.

## Acceptance Criteria

- **AC1.** Деталь задачи открывается с клавиатуры в списке и на доске
  (Tab → Enter/Space); e2e/юнит-тест подтверждает.
- **AC2.** Чекбоксы и select-all имеют доступные имена и состояние.
- **AC3.** Загрузка и bulk-действия объявляются скринридеру
  (`role=status`/`aria-live`).
- **AC4.** Интерактивные элементы ≥ 44×44 на мобиле; хедер переносится на
  узких экранах.
- **AC5.** Существующие тесты Delivery зелёные; визуальный стиль не изменён.

## Design gate

- Level: standard
- Design: `## Design` при старте
- Open questions: 1 — считать ли 44px обязательным для всех фильтров
- Approved: — (ожидается)

## DoD

- [ ] AC1–AC5 с evidence.
- [ ] Design записан и утверждён до кода.
- [ ] PROJECT_STATUS/CHANGELOG.
