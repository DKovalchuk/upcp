import { renderHook, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { ApiError } from '@/lib/api/client';
import { useMoveTask } from './use-tasks';

vi.mock('@/lib/api', () => ({
  moveTask: vi.fn(),
}));

vi.mock('@/lib/toast', () => ({
  showToast: {
    info: vi.fn(),
    error: vi.fn(),
    success: vi.fn(),
    mutationError: vi.fn(),
  },
}));

import { moveTask } from '@/lib/api';
import { showToast } from '@/lib/toast';

const mockMoveTask = vi.mocked(moveTask);

function harness() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const invalidate = vi.spyOn(client, 'invalidateQueries');
  function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  }
  return { invalidate, wrapper: Wrapper };
}

describe('useMoveTask', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('refetches and explains a 409 instead of showing a generic error', async () => {
    mockMoveTask.mockRejectedValue(new ApiError("task state changed: expected 'ready'", 409));
    const { invalidate, wrapper } = harness();
    const { result } = renderHook(() => useMoveTask(), { wrapper });

    result.current.mutate({ id: 'task-1', status: 'done' });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(showToast.info).toHaveBeenCalledWith(expect.stringContaining('изменилась'));
    expect(showToast.error).not.toHaveBeenCalled();
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['tasks'] });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['tasks', 'task-1'] });
  });

  it('keeps the generic error for anything that is not a conflict', async () => {
    mockMoveTask.mockRejectedValue(new ApiError('boom', 500));
    const { wrapper } = harness();
    const { result } = renderHook(() => useMoveTask(), { wrapper });

    result.current.mutate({ id: 'task-1', status: 'done' });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(showToast.error).toHaveBeenCalled();
    expect(showToast.info).not.toHaveBeenCalled();
  });
});
