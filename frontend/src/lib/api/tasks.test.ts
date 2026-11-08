import { describe, expect, it, vi, beforeEach } from 'vitest';

vi.mock('./client', () => ({
  apiRequest: vi.fn(),
  paginationParams: vi.fn(() => ''),
}));

import { apiRequest } from './client';
import { fetchAllProjectTasks } from './tasks';

const mockApi = vi.mocked(apiRequest);

function page(ids: string[], total: number, offset = 0) {
  return {
    items: ids.map((id) => ({ id, title: id })),
    total,
    offset,
    limit: 100,
  };
}

describe('fetchAllProjectTasks', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('pages through the project task list until total is reached', async () => {
    mockApi
      .mockResolvedValueOnce(page(['t1'], 3, 0) as never)
      .mockResolvedValueOnce(page(['t2', 't3'], 3, 1) as never);

    const result = await fetchAllProjectTasks('p1');

    expect(result.items.map((t) => t.id)).toEqual(['t1', 't2', 't3']);
    expect(result.total).toBe(3);
    expect(mockApi).toHaveBeenNthCalledWith(
      1,
      '/api/v1/projects/p1/tasks?offset=0&limit=100',
    );
    expect(mockApi).toHaveBeenNthCalledWith(
      2,
      '/api/v1/projects/p1/tasks?offset=1&limit=100',
    );
    expect(mockApi).toHaveBeenCalledTimes(2);
  });

  it('stops after one short page', async () => {
    mockApi.mockResolvedValueOnce(page(['t1', 't2'], 2) as never);

    const result = await fetchAllProjectTasks('p1');

    expect(result.items).toHaveLength(2);
    expect(mockApi).toHaveBeenCalledTimes(1);
  });

  it('forwards filters to every page', async () => {
    mockApi.mockResolvedValueOnce(page([], 0) as never);

    await fetchAllProjectTasks('p1', { status: 'in_progress', search: 'auth' });

    expect(mockApi).toHaveBeenCalledWith(
      '/api/v1/projects/p1/tasks?status=in_progress&search=auth&offset=0&limit=100',
    );
  });
});
