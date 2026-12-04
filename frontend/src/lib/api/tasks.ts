import type {
  Task,
  TaskCreate,
  TaskUpdate,
  TaskClaim,
  Heartbeat,
  ClarificationRequest,
  AgentMe,
  AgentEvent,
} from '@/types/task';
import type { Subtask, SubtaskCreate, SubtaskUpdate } from '@/types/subtask';
import type { PaginatedResponse } from '@/types/api';
import { apiRequest, paginationParams } from './client';

// ── Tasks ──

export async function fetchTasks(
  featureId: string,
  pagination?: { offset?: number; limit?: number },
  filters?: { status?: string; priority?: number; search?: string },
): Promise<PaginatedResponse<Task>> {
  const params = new URLSearchParams(paginationParams(pagination));
  if (filters?.status) params.set('status', filters.status);
  if (filters?.priority !== undefined) params.set('priority', String(filters.priority));
  if (filters?.search) params.set('search', filters.search);
  return apiRequest<PaginatedResponse<Task>>(
    `/api/v1/features/${featureId}/tasks?${params}`,
  );
}

export async function fetchProjectTasks(
  projectId: string,
  filters?: { status?: string; feature_id?: string; assignee_type?: string; priority?: number; search?: string },
  pagination?: { offset?: number; limit?: number }
): Promise<PaginatedResponse<Task>> {
  const params = new URLSearchParams();
  if (filters?.status) params.set('status', filters.status);
  if (filters?.feature_id) params.set('feature_id', filters.feature_id);
  if (filters?.assignee_type) params.set('assignee_type', filters.assignee_type);
  if (filters?.priority !== undefined) params.set('priority', String(filters.priority));
  if (filters?.search) params.set('search', filters.search);
  if (pagination?.offset !== undefined) params.set('offset', String(pagination.offset));
  if (pagination?.limit !== undefined) params.set('limit', String(pagination.limit));
  const qs = params.toString();
  return apiRequest<PaginatedResponse<Task>>(
    `/api/v1/projects/${projectId}/tasks${qs ? '?' + qs : ''}`
  );
}

export async function fetchTask(id: string): Promise<Task> {
  return apiRequest<Task>(`/api/v1/tasks/${id}`);
}

const PROJECT_TASK_PAGE_LIMIT = 100;
const PROJECT_TASK_HARD_CAP = 1000;

/**
 * Load every task of a project (the API caps one page at 100).
 * The kanban board and the overview widgets need the full set — a single
 * default page silently hid 34 of 54 dev tasks (TASK-0187).
 */
export async function fetchAllProjectTasks(
  projectId: string,
  filters?: {
    status?: string;
    feature_id?: string;
    assignee_type?: string;
    priority?: number;
    search?: string;
  },
): Promise<PaginatedResponse<Task>> {
  const items: Task[] = [];
  let total = 0;
  let offset = 0;

  while (items.length < PROJECT_TASK_HARD_CAP) {
    const page = await fetchProjectTasks(projectId, filters, {
      offset,
      limit: PROJECT_TASK_PAGE_LIMIT,
    });
    total = page.total;
    items.push(...page.items);
    offset += page.items.length;
    if (page.items.length === 0 || items.length >= total) break;
  }

  return {
    items,
    total: Math.max(total, items.length),
    offset: 0,
    limit: items.length,
  };
}

export async function createTask(featureId: string, data: TaskCreate): Promise<Task> {
  return apiRequest<Task>(`/api/v1/features/${featureId}/tasks`, {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function updateTask(id: string, data: TaskUpdate): Promise<Task> {
  return apiRequest<Task>(`/api/v1/tasks/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  });
}

/**
 * Board/detail move: the backend walks the lifecycle path (TASK-0187), so
 * Backlog → In Progress is a single request instead of a 422.
 */
export async function moveTask(id: string, status: string): Promise<Task> {
  return apiRequest<Task>(`/api/v1/tasks/${id}/move`, {
    method: 'POST',
    body: JSON.stringify({ status }),
  });
}

export async function deleteTask(id: string): Promise<void> {
  return apiRequest<void>(`/api/v1/tasks/${id}`, {
    method: 'DELETE',
  });
}

export async function completeTask(id: string): Promise<{ id: string; status: string }> {
  return apiRequest<{ id: string; status: string }>(`/api/v1/tasks/${id}/complete`, {
    method: 'POST',
  });
}

export async function bulkUpdateTasks(
  taskIds: string[],
  updates: { status?: string; priority?: number; assignee_type?: string; assignee_id?: string }
): Promise<{ updated: number }> {
  return apiRequest<{ updated: number }>('/api/v1/tasks/bulk', {
    method: 'PATCH',
    body: JSON.stringify({ task_ids: taskIds, updates }),
  });
}

// ── Subtasks ──

export async function fetchSubtasks(taskId: string): Promise<Subtask[]> {
  const data = await apiRequest<PaginatedResponse<Subtask>>(
    `/api/v1/tasks/${taskId}/subtasks`
  );
  return data.items ?? [];
}

export async function fetchSubtask(id: string): Promise<Subtask> {
  return apiRequest<Subtask>(`/api/v1/subtasks/${id}`);
}

// ── Comments ──

export interface Comment {
  id: string;
  task_id: string;
  author_type: string;
  author_id: string;
  body: string;
  parent_id: string | null;
  created_at: string | null;
}

export async function fetchComments(taskId: string): Promise<Comment[]> {
  const data = await apiRequest<{ items: Comment[] }>(`/api/v1/tasks/${taskId}/comments`);
  return data.items ?? [];
}

export async function createComment(
  taskId: string,
  body: string,
  authorType?: string,
  authorId?: string,
  parentId?: string
): Promise<Comment> {
  const params = new URLSearchParams({ body });
  if (authorType) params.set('author_type', authorType);
  if (authorId) params.set('author_id', authorId);
  if (parentId) params.set('parent_id', parentId);
  return apiRequest<Comment>(`/api/v1/tasks/${taskId}/comments?${params}`, {
    method: 'POST',
  });
}

// ── Audit Export ──

export async function exportAuditCsv(projectId: string): Promise<string> {
  const response = await fetch(`/api/v1/audit/export?project_id=${projectId}&format=csv`);
  return response.text();
}

export async function createSubtask(taskId: string, data: SubtaskCreate): Promise<Subtask> {
  return apiRequest<Subtask>(`/api/v1/tasks/${taskId}/subtasks`, {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function updateSubtask(id: string, data: SubtaskUpdate): Promise<Subtask> {
  return apiRequest<Subtask>(`/api/v1/subtasks/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  });
}

export async function deleteSubtask(id: string): Promise<void> {
  return apiRequest<void>(`/api/v1/subtasks/${id}`, {
    method: 'DELETE',
  });
}

// ── Agent Workflow (write) ──

export async function claimTask(
  taskId: string,
  contextSnapshot?: string
): Promise<TaskClaim> {
  return apiRequest<TaskClaim>(`/api/v1/tasks/${taskId}/claim`, {
    method: 'POST',
    body: JSON.stringify({ context_snapshot: contextSnapshot }),
  });
}

export async function releaseTask(taskId: string): Promise<{ ok: boolean }> {
  return apiRequest<{ ok: boolean }>(`/api/v1/tasks/${taskId}/release`, {
    method: 'POST',
  });
}

export async function sendHeartbeat(
  taskId: string,
  data: {
    progress_percent: number;
    current_step: string;
    next_step: string;
    blockers?: string;
    eta?: string;
  }
): Promise<{ ok: boolean }> {
  return apiRequest<{ ok: boolean }>(`/api/v1/tasks/${taskId}/heartbeat`, {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function updateProgress(
  taskId: string,
  progressPercent: number
): Promise<{ ok: boolean }> {
  return apiRequest<{ ok: boolean }>(`/api/v1/tasks/${taskId}/progress`, {
    method: 'POST',
    body: JSON.stringify({ progress_percent: progressPercent }),
  });
}

// ── Task Workflow (read) ──

export async function fetchTaskClaims(
  taskId: string
): Promise<{ items: TaskClaim[] }> {
  return apiRequest<{ items: TaskClaim[] }>(`/api/v1/tasks/${taskId}/claims`);
}

export async function fetchTaskHeartbeats(
  taskId: string
): Promise<{ items: Heartbeat[] }> {
  return apiRequest<{ items: Heartbeat[] }>(`/api/v1/tasks/${taskId}/heartbeats`);
}

export async function fetchTaskClarifications(
  taskId: string
): Promise<{ items: ClarificationRequest[] }> {
  return apiRequest<{ items: ClarificationRequest[] }>(
    `/api/v1/tasks/${taskId}/clarifications`
  );
}

export async function answerClarification(
  clarificationId: string,
  answer: string
): Promise<{ id: string; state: string; answer: string }> {
  return apiRequest(`/api/v1/clarifications/${clarificationId}/answer`, {
    method: 'POST',
    body: JSON.stringify({ answer }),
  });
}

// ── Agent Self-Service ──

export async function getAgentMe(): Promise<AgentMe> {
  return apiRequest<AgentMe>('/api/v1/agent/me');
}

export async function getAgentInbox(
  since?: string
): Promise<{ events: AgentEvent[] }> {
  const params = since ? `?since=${encodeURIComponent(since)}` : '';
  return apiRequest<{ events: AgentEvent[] }>(`/api/v1/agent/inbox${params}`);
}

export async function getAgentPlaybook(): Promise<{ content: string }> {
  return apiRequest<{ content: string }>('/api/v1/agent/playbook');
}
