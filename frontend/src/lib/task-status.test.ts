import { describe, expect, it } from 'vitest';
import {
  BOARD_COLUMNS,
  columnForStatus,
  statusLabel,
  statusesForColumn,
} from './task-status';

describe('task-status', () => {
  it('maps backend lifecycle statuses to the right board column', () => {
    expect(columnForStatus('backlog')).toBe('backlog');
    expect(columnForStatus('ready')).toBe('backlog');
    expect(columnForStatus('claimed')).toBe('in_progress');
    expect(columnForStatus('in_progress')).toBe('in_progress');
    expect(columnForStatus('blocked')).toBe('in_progress');
    expect(columnForStatus('needs_clarification')).toBe('in_progress');
    expect(columnForStatus('changes_requested')).toBe('in_progress');
    expect(columnForStatus('ready_for_review')).toBe('ready_for_review');
    expect(columnForStatus('done')).toBe('done');
    expect(columnForStatus('cancelled')).toBe('done');
  });

  it('falls back to backlog for unknown statuses', () => {
    expect(columnForStatus('in-progress')).toBe('backlog');
    expect(columnForStatus('')).toBe('backlog');
  });

  it('defines four columns with canonical drop targets', () => {
    expect(BOARD_COLUMNS.map((c) => c.key)).toEqual([
      'backlog',
      'in_progress',
      'ready_for_review',
      'done',
    ]);
    expect(BOARD_COLUMNS.map((c) => c.target)).toEqual([
      'backlog',
      'in_progress',
      'ready_for_review',
      'done',
    ]);
  });

  it('lists every lifecycle status under exactly one column', () => {
    const all = BOARD_COLUMNS.flatMap((c) => statusesForColumn(c.key));
    expect(new Set(all).size).toBe(all.length);
    expect(all).toContain('in_progress');
    expect(all).toContain('cancelled');
  });

  it('labels statuses without leaking underscores', () => {
    expect(statusLabel('in_progress')).toBe('In Progress');
    expect(statusLabel('ready_for_review')).toBe('Ready for Review');
    expect(statusLabel('changes_requested')).toBe('Changes Requested');
    expect(statusLabel('in-progress')).toBe('In Progress');
  });
});
