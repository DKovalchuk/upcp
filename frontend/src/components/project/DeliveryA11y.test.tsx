import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { DeliveryPage } from './DeliveryPage';
import { BoardView } from './BoardView';

vi.mock('@tanstack/react-router', async () => {
  const actual = await vi.importActual('@tanstack/react-router');
  return {
    ...actual,
    useLocation: () => ({ pathname: '/projects/proj-1/delivery' }),
    useSearch: () => ({}),
    useNavigate: () => vi.fn(),
  };
});

vi.mock('@tanstack/react-query', async () => {
  const actual = await vi.importActual('@tanstack/react-query');
  return { ...actual, useQuery: vi.fn() };
});

vi.mock('@/hooks/use-features', () => ({
  useFeatures: vi.fn(),
  useCreateFeature: vi.fn(),
  useDeleteFeature: vi.fn(),
}));

vi.mock('@/hooks/use-tasks', () => ({
  useTasks: vi.fn(),
  useTask: vi.fn(() => ({ data: null, isLoading: false })),
  useCreateTask: vi.fn(),
  useUpdateTask: vi.fn(),
  useMoveTask: vi.fn(() => ({ mutateAsync: vi.fn(), isPending: false })),
  useDeleteTask: vi.fn(),
  useBulkUpdateTasks: vi.fn(() => ({ mutateAsync: vi.fn() })),
}));

vi.mock('@/lib/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/lib/api')>()),
  fetchAllProjectTasks: vi.fn(() => Promise.resolve({ items: [], total: 0 })),
}));

vi.mock('@/hooks/use-quality', () => ({
  useAcceptanceCriteria: vi.fn(() => ({ data: [] })),
  useDoDItems: vi.fn(() => ({ data: [] })),
  useCreateAcceptanceCriterion: vi.fn(() => ({ mutateAsync: vi.fn() })),
  useCreateDoDItem: vi.fn(() => ({ mutateAsync: vi.fn() })),
  useSubmitReviewVerdict: vi.fn(() => ({ mutateAsync: vi.fn() })),
  useDeleteAcceptanceCriterion: vi.fn(() => ({ mutateAsync: vi.fn() })),
  useDeleteDoDItem: vi.fn(() => ({ mutateAsync: vi.fn() })),
}));

vi.mock('@/hooks/use-subtasks', () => ({
  useSubtasks: vi.fn(() => ({ data: [] })),
  useCreateSubtask: vi.fn(() => ({ mutateAsync: vi.fn() })),
  useDeleteSubtask: vi.fn(() => ({ mutateAsync: vi.fn() })),
}));

vi.mock('@/hooks/use-task-execution', () => ({
  useTaskClaims: vi.fn(() => ({ data: { items: [], total: 0 }, isLoading: false })),
  useTaskHeartbeats: vi.fn(() => ({ data: { items: [], total: 0 }, isLoading: false })),
  useReleaseTask: vi.fn(() => ({ mutateAsync: vi.fn(), isPending: false })),
}));

vi.mock('@/hooks/use-git-links', () => ({
  useGitLinks: vi.fn(() => ({ data: { items: [], total: 0 }, isLoading: false })),
}));

vi.mock('@/hooks/use-components', () => ({
  useComponents: vi.fn(() => ({ data: [] })),
}));

vi.mock('@/hooks/use-modules', () => ({
  useModules: vi.fn(() => ({ data: [] })),
}));

vi.mock('@/lib/toast', () => ({
  showToast: {
    created: vi.fn(),
    updated: vi.fn(),
    deleted: vi.fn(),
    error: vi.fn(),
    mutationError: vi.fn(),
    success: vi.fn(),
    info: vi.fn(),
  },
}));

import { useQuery } from '@tanstack/react-query';
import { useFeatures, useCreateFeature, useDeleteFeature } from '@/hooks/use-features';
import { useTasks, useCreateTask, useMoveTask } from '@/hooks/use-tasks';

const mockUseQuery = vi.mocked(useQuery);
const mockUseFeatures = vi.mocked(useFeatures);
const mockUseCreateFeature = vi.mocked(useCreateFeature);
const mockUseDeleteFeature = vi.mocked(useDeleteFeature);
const mockUseTasks = vi.mocked(useTasks);
const mockUseCreateTask = vi.mocked(useCreateTask);
const mockUseMoveTask = vi.mocked(useMoveTask);

const FEATURE = {
  items: [
    {
      id: 'f1',
      project_id: 'p1',
      name: 'Auth',
      slug: 'auth',
      description: null,
      status: 'backlog',
      component_id: null,
      created_at: '',
      updated_at: '',
    },
  ],
  total: 1,
  offset: 0,
  limit: 20,
};

const TASK = {
  id: 't1',
  feature_id: 'f1',
  title: 'Login form',
  description: null,
  status: 'backlog',
  priority: 1,
  assignee_type: null,
  assignee_id: null,
  component_id: null,
  module_id: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-07-24T00:00:00Z',
};

function renderDelivery(tasks = [TASK], loading = false) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  mockUseFeatures.mockReturnValue({
    data: FEATURE,
    isLoading: false,
  } as ReturnType<typeof useFeatures>);
  mockUseTasks.mockReturnValue({
    data: loading ? undefined : { items: tasks, total: tasks.length, offset: 0, limit: 20 },
    isLoading: loading,
  } as ReturnType<typeof useTasks>);
  return render(
    <QueryClientProvider client={client}>
      <DeliveryPage />
    </QueryClientProvider>
  );
}

async function openExpandedList() {
  fireEvent.click(screen.getByRole('button', { name: 'List view' }));
  fireEvent.click(await screen.findByRole('button', { name: /Auth/ }));
}

function renderBoard(tasks: unknown[], loading = false) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  mockUseQuery.mockReturnValue({
    data: loading ? undefined : { items: tasks, total: tasks.length, offset: 0, limit: 100 },
    isLoading: loading,
  } as ReturnType<typeof useQuery>);
  const onSelectTask = vi.fn();
  return {
    onSelectTask,
    ...render(
      <QueryClientProvider client={client}>
        <BoardView
          projectId="p1"
          features={[
            {
              id: 'f1',
              project_id: 'p1',
              name: 'Auth',
              slug: 'auth',
              description: null,
              status: 'backlog',
              component_id: null,
              created_at: '',
              updated_at: '',
            },
          ]}
          search=""
          onSelectTask={onSelectTask}
        />
      </QueryClientProvider>
    ),
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  mockUseCreateFeature.mockReturnValue({ mutateAsync: vi.fn() } as ReturnType<typeof useCreateFeature>);
  mockUseDeleteFeature.mockReturnValue({ mutateAsync: vi.fn() } as ReturnType<typeof useDeleteFeature>);
  mockUseCreateTask.mockReturnValue({ mutateAsync: vi.fn() } as ReturnType<typeof useCreateTask>);
  mockUseMoveTask.mockReturnValue({ mutateAsync: vi.fn(), isPending: false } as ReturnType<typeof useMoveTask>);
});

describe('Delivery accessibility (TASK-0204)', () => {
  it('AC1 list: the row title is a focusable button opened with Enter', async () => {
    renderDelivery();
    await openExpandedList();

    const opener = screen.getByRole('button', { name: 'Open task "Login form"' });
    opener.focus();
    expect(document.activeElement).toBe(opener);

    fireEvent.keyDown(opener, { key: 'Enter' });
    expect(await screen.findByRole('dialog')).toBeInTheDocument();
  });

  it('AC1 board: the card title is a focusable button opened with Space', async () => {
    const { onSelectTask } = renderBoard([TASK]);

    const opener = screen.getByRole('button', { name: 'Open task "Login form"' });
    opener.focus();
    expect(document.activeElement).toBe(opener);

    fireEvent.keyDown(opener, { key: ' ' });
    expect(onSelectTask).toHaveBeenCalledWith('t1');
  });

  it('AC2: select-all and row checkboxes expose name and state', async () => {
    const secondTask = { ...TASK, id: 't2', title: 'Register form' };
    renderDelivery([TASK, secondTask]);
    await openExpandedList();

    const selectAll = screen.getByRole('checkbox', { name: 'Select all tasks' });
    expect(selectAll).toHaveAttribute('aria-checked', 'false');

    const rowBox = screen.getByRole('checkbox', { name: 'Select task "Login form"' });
    expect(rowBox).toHaveAttribute('aria-checked', 'false');
    fireEvent.click(rowBox);
    expect(rowBox).toHaveAttribute('aria-checked', 'true');
    // one of two selected → the master box reports the tri-state
    expect(selectAll).toHaveAttribute('aria-checked', 'mixed');
    expect(screen.getByText('1 selected')).toBeInTheDocument();

    fireEvent.click(selectAll);
    expect(selectAll).toHaveAttribute('aria-checked', 'true');
    expect(screen.getByText('2 selected')).toBeInTheDocument();
  });

  it('AC3: the task-loading skeleton announces busy state', async () => {
    renderDelivery([TASK], true);
    await openExpandedList();

    const status = await screen.findByRole('status');
    expect(status).toHaveAttribute('aria-busy', 'true');
    expect(status).toHaveAccessibleName(/loading tasks/i);
  });

  it('AC3: the bulk toolbar announces the selection count', async () => {
    renderDelivery();
    await openExpandedList();

    fireEvent.click(screen.getByRole('checkbox', { name: 'Select task "Login form"' }));
    const announced = screen.getByText('1 selected').closest('[aria-live]');
    expect(announced).toHaveAttribute('aria-live', 'polite');
  });

  it('AC3: the search field has an accessible name', async () => {
    renderDelivery();
    expect(screen.getByRole('searchbox', { name: /filter features/i })).toBeInTheDocument();
  });

  it('AC4: the search field and header adapt to narrow screens', async () => {
    renderDelivery();
    const header = screen.getByRole('heading', { name: 'Delivery' }).parentElement;
    expect(header).toHaveClass('flex-wrap');

    expect(screen.getByPlaceholderText('Filter features...')).toHaveClass('min-h-11');
  });

  it('AC4: the board move menu keeps a 44px mobile target', async () => {
    renderBoard([TASK]);
    const menu = screen.getByRole('button', { name: /Move "Login form"/ });
    expect(menu).toHaveClass('min-h-[44px]');
    expect(menu).toHaveClass('min-w-[44px]');
    expect(menu).toHaveClass('sm:min-h-7');
  });

  it('AC4: the loading board collapses to one column on mobile', async () => {
    const { container } = renderBoard([], true);
    const grid = container.firstElementChild as HTMLElement;
    expect(grid).toHaveClass('grid-cols-1');
    expect(grid).not.toHaveClass('grid-cols-4');
  });
});
