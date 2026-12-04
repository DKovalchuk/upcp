import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  fetchTasks,
  fetchTask,
  createTask,
  updateTask,
  moveTask,
  deleteTask,
  completeTask,
  bulkUpdateTasks,
  fetchComments,
  createComment,
} from '@/lib/api';
import { ApiError } from '@/lib/api/client';
import { showToast } from '@/lib/toast';
import type { TaskCreate, TaskUpdate } from '@/types/task';

export function useTasks(
  featureId: string,
  pagination?: { offset?: number; limit?: number },
  filters?: { status?: string; priority?: number; search?: string },
) {
  return useQuery({
    queryKey: ['tasks', featureId, pagination, filters],
    queryFn: () => fetchTasks(featureId, pagination, filters),
    enabled: !!featureId,
  });
}

export function useTask(id: string) {
  return useQuery({
    queryKey: ['tasks', id],
    queryFn: () => fetchTask(id),
    enabled: !!id,
  });
}

export function useCreateTask() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      featureId,
      data,
    }: {
      featureId: string;
      data: TaskCreate;
    }) => createTask(featureId, data),
    onSuccess: (_, { featureId }) => {
      queryClient.invalidateQueries({ queryKey: ['tasks', featureId] });
    },
  });
}

export function useUpdateTask() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: TaskUpdate }) =>
      updateTask(id, data),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      queryClient.invalidateQueries({ queryKey: ['tasks', id] });
    },
  });
}

export function useMoveTask() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      moveTask(id, status),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      queryClient.invalidateQueries({ queryKey: ['tasks', id] });
      queryClient.invalidateQueries({ queryKey: ['project-tasks'] });
    },
    onError: (error, { id }) => {
      // SPEC-0041: the task changed while it was being dragged. Refetch so the
      // card sits in the column the server actually has, and say so plainly.
      if (error instanceof ApiError && error.status === 409) {
        showToast.info('Задача изменилась — обновляю');
      } else {
        showToast.error('Не удалось переместить задачу');
      }
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      queryClient.invalidateQueries({ queryKey: ['tasks', id] });
      queryClient.invalidateQueries({ queryKey: ['project-tasks'] });
    },
  });
}

export function useDeleteTask() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => deleteTask(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
    },
  });
}

export function useCompleteTask() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => completeTask(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      queryClient.invalidateQueries({ queryKey: ['tasks', id] });
    },
  });
}

export function useBulkUpdateTasks() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      taskIds,
      updates,
    }: {
      taskIds: string[];
      updates: { status?: string; priority?: number; assignee_type?: string; assignee_id?: string };
    }) => bulkUpdateTasks(taskIds, updates),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
    },
  });
}

export function useComments(taskId: string) {
  return useQuery({
    queryKey: ['comments', taskId],
    queryFn: () => fetchComments(taskId),
    enabled: !!taskId,
  });
}

export function useCreateComment(taskId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ body, parentId }: { body: string; parentId?: string }) =>
      createComment(taskId, body, undefined, undefined, parentId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['comments', taskId] });
    },
  });
}
