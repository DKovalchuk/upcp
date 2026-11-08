/**
 * Canonical task status vocabulary shared by the board, the task detail
 * panel and the create/edit forms (TASK-0187).
 *
 * The backend lifecycle uses snake_case (`in_progress`, `ready_for_review`);
 * the UI used to send hyphenated names (`in-progress`, `review`) which the
 * API rejects with 422. Everything user-facing must come from here.
 */

export const TASK_STATUSES = [
  'backlog',
  'ready',
  'claimed',
  'in_progress',
  'blocked',
  'needs_clarification',
  'ready_for_review',
  'changes_requested',
  'done',
  'cancelled',
] as const;

export type TaskStatus = (typeof TASK_STATUSES)[number];

const STATUS_LABELS: Record<string, string> = {
  backlog: 'Backlog',
  ready: 'Ready',
  claimed: 'Claimed',
  in_progress: 'In Progress',
  'in-progress': 'In Progress',
  blocked: 'Blocked',
  needs_clarification: 'Needs Clarification',
  ready_for_review: 'Ready for Review',
  review: 'Review',
  changes_requested: 'Changes Requested',
  done: 'Done',
  cancelled: 'Cancelled',
};

export function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? status;
}

export type BoardColumnKey = 'backlog' | 'in_progress' | 'ready_for_review' | 'done';

export interface BoardColumn {
  key: BoardColumnKey;
  label: string;
  /** Status persisted when a card is dropped on this column. */
  target: TaskStatus;
  statuses: readonly string[];
}

export const BOARD_COLUMNS: readonly BoardColumn[] = [
  {
    key: 'backlog',
    label: 'Backlog',
    target: 'backlog',
    statuses: ['backlog', 'ready'],
  },
  {
    key: 'in_progress',
    label: 'In Progress',
    target: 'in_progress',
    statuses: [
      'claimed',
      'in_progress',
      'blocked',
      'needs_clarification',
      'changes_requested',
    ],
  },
  {
    key: 'ready_for_review',
    label: 'Review',
    target: 'ready_for_review',
    statuses: ['ready_for_review'],
  },
  {
    key: 'done',
    label: 'Done',
    target: 'done',
    statuses: ['done', 'cancelled'],
  },
] as const;

const STATUS_TO_COLUMN: Record<string, BoardColumnKey> = Object.fromEntries(
  BOARD_COLUMNS.flatMap((column) =>
    column.statuses.map((status) => [status, column.key] as const),
  ),
);

export function columnForStatus(status: string): BoardColumnKey {
  return STATUS_TO_COLUMN[status] ?? 'backlog';
}

export function statusesForColumn(key: BoardColumnKey): readonly string[] {
  return BOARD_COLUMNS.find((column) => column.key === key)?.statuses ?? [];
}

export function targetStatusForColumn(key: BoardColumnKey): TaskStatus {
  return BOARD_COLUMNS.find((column) => column.key === key)?.target ?? 'backlog';
}
