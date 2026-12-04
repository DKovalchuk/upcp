import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  DndContext,
  DragOverlay,
  PointerSensor,
  KeyboardSensor,
  useSensor,
  useSensors,
  closestCenter,
  type DragStartEvent,
  type DragEndEvent,
} from '@dnd-kit/core';
import { useDroppable } from '@dnd-kit/core';
import { useDraggable } from '@dnd-kit/core';
import { MoreHorizontal, User } from 'lucide-react';
import { fetchAllProjectTasks } from '@/lib/api';
import { useMoveTask } from '@/hooks/use-tasks';
import { StatusBadge } from '@/components/ui/StatusBadge';
import { PriorityDot } from '@/components/ui/PriorityDot';
import { AgentAvatar } from '@/components/ui/AgentAvatar';
import { Skeleton } from '@/components/ui/skeleton';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { showToast } from '@/lib/toast';
import {
  BOARD_COLUMNS,
  columnForStatus,
  statusLabel,
  targetStatusForColumn,
  type BoardColumnKey,
} from '@/lib/task-status';
import type { Task } from '@/types/task';
import type { Feature } from '@/types/feature';

interface BoardViewProps {
  projectId: string;
  features: Feature[];
  search: string;
  onSelectTask: (taskId: string) => void;
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function TaskCardMenu({
  task,
  onMove,
  disabled,
}: {
  task: Task;
  onMove: (task: Task, column: BoardColumnKey) => void;
  disabled: boolean;
}) {
  const currentColumn = columnForStatus(task.status);

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={<Button variant="ghost" size="icon" />}
        className="min-h-[44px] min-w-[44px] shrink-0 text-muted-foreground opacity-60 transition-opacity hover:opacity-100 focus-visible:opacity-100 sm:min-h-7 sm:min-w-7"
        aria-label={`Move "${task.title}"`}
        onPointerDown={(event) => event.stopPropagation()}
        onClick={(event) => event.stopPropagation()}
        disabled={disabled}
      >
        <MoreHorizontal className="h-4 w-4" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-48">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="text-xs text-muted-foreground">
            Move to
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          {BOARD_COLUMNS.map((column) => (
            <DropdownMenuItem
              key={column.key}
              disabled={column.key === currentColumn}
              onClick={(event) => {
                event.stopPropagation();
                onMove(task, column.key);
              }}
            >
              {column.label}
            </DropdownMenuItem>
          ))}
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function DraggableTaskCard({
  task,
  featureName,
  onSelectTask,
  onMove,
  movePending,
}: {
  task: Task;
  featureName?: string;
  onSelectTask: (id: string) => void;
  onMove: (task: Task, column: BoardColumnKey) => void;
  movePending: boolean;
}) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({
    id: task.id,
    data: { task },
  });

  const { role: _role, ...restAttributes } = attributes;
  const assignee = task.assignee_id ?? null;

  return (
    <div
      ref={setNodeRef}
      role="listitem"
      data-draggable
      {...listeners}
      {...restAttributes}
      aria-roledescription="draggable"
      className={`group relative rounded-lg border bg-card p-3 shadow-sm transition-all hover:border-primary/40 hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
        isDragging ? 'opacity-50' : ''
      } cursor-grab active:cursor-grabbing`}
      onClick={() => {
        if (!isDragging) onSelectTask(task.id);
      }}
    >
      <div className="flex items-start justify-between gap-2">
        <button
          type="button"
          className="min-w-0 flex-1 text-left text-sm font-medium leading-snug line-clamp-2"
          title={task.title}
          aria-label={`Open task "${task.title}"`}
          onClick={(event) => {
            event.stopPropagation();
            onSelectTask(task.id);
          }}
          onKeyDown={(event) => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault();
              event.stopPropagation();
              onSelectTask(task.id);
            }
          }}
        >
          {task.title}
        </button>
        <TaskCardMenu task={task} onMove={onMove} disabled={movePending} />
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <PriorityDot priority={task.priority} showLabel size="sm" />
        {featureName && (
          <span className="max-w-[11rem] truncate rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
            {featureName}
          </span>
        )}
      </div>

      <div className="mt-3 flex items-center justify-between gap-2">
        <StatusBadge status={task.status} size="sm" />
        {assignee && (
          <div className="flex min-w-0 items-center gap-1.5 text-xs text-muted-foreground">
            {task.assignee_type === 'agent' ? (
              <AgentAvatar name={assignee} size="sm" />
            ) : (
              <User className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            )}
            <span className="truncate">{assignee}</span>
          </div>
        )}
      </div>
    </div>
  );
}

function DroppableColumn({
  columnKey,
  children,
}: {
  columnKey: string;
  children: React.ReactNode;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: columnKey });

  return (
    <div
      ref={setNodeRef}
      data-droppable
      role="list"
      aria-labelledby={`board-col-${columnKey}`}
      className={`min-h-[200px] space-y-2 rounded-lg border border-dashed p-2 transition-colors ${
        isOver ? 'border-primary bg-primary/5' : ''
      }`}
    >
      {children}
    </div>
  );
}

export function BoardView({ projectId, features, search, onSelectTask }: BoardViewProps) {
  const moveTask = useMoveTask();
  const [activeTask, setActiveTask] = useState<Task | null>(null);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor),
  );

  const { data, isLoading } = useQuery({
    queryKey: ['project-tasks', projectId],
    queryFn: () => fetchAllProjectTasks(projectId),
    enabled: !!projectId,
  });

  const allTasksList = useMemo(() => data?.items ?? [], [data]);

  const filteredTasks = useMemo(() => {
    if (!search) return allTasksList;
    const q = search.toLowerCase();
    return allTasksList.filter(
      (t) =>
        t.title.toLowerCase().includes(q) ||
        t.description?.toLowerCase().includes(q),
    );
  }, [allTasksList, search]);

  const tasksByColumn = useMemo(() => {
    const map = Object.fromEntries(
      BOARD_COLUMNS.map((column) => [column.key, [] as Task[]]),
    ) as Record<BoardColumnKey, Task[]>;
    for (const task of filteredTasks) {
      map[columnForStatus(task.status)].push(task);
    }
    return map;
  }, [filteredTasks]);

  const featureNameMap = useMemo(() => {
    const map: Record<string, string> = {};
    for (const f of features) {
      map[f.id] = f.name;
    }
    return map;
  }, [features]);

  const handleMove = async (task: Task, column: BoardColumnKey) => {
    // Dropping a card inside its own column is a reorder, not a status
    // change — otherwise a cancelled card in Done would silently reopen
    // and complete itself when the target status differs (TASK-0187).
    if (columnForStatus(task.status) === column) return;
    const target = targetStatusForColumn(column);
    try {
      await moveTask.mutateAsync({ id: task.id, status: target });
      showToast.updated('Task');
    } catch (error) {
      showToast.error(errorMessage(error, `Failed to move task to ${statusLabel(target)}`));
    }
  };

  const handleDragStart = (event: DragStartEvent) => {
    const task = event.active.data.current?.task as Task | undefined;
    if (task) setActiveTask(task);
  };

  const handleDragEnd = async (event: DragEndEvent) => {
    setActiveTask(null);
    const { active, over } = event;
    if (!over) return;

    const task = active.data.current?.task as Task | undefined;
    const column = BOARD_COLUMNS.find((candidate) => candidate.key === over.id);
    if (!task || !column) return;
    await handleMove(task, column.key);
  };

  if (isLoading && allTasksList.length === 0) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {BOARD_COLUMNS.map((col) => (
          <div key={col.key} className="space-y-2">
            <Skeleton className="h-8 w-full" />
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-20 w-full rounded-lg" />
            ))}
          </div>
        ))}
      </div>
    );
  }

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={closestCenter}
      onDragStart={handleDragStart}
      onDragEnd={handleDragEnd}
    >
      <div
        className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
        role="group"
        aria-label="Task board"
      >
        {BOARD_COLUMNS.map((col) => (
          <div key={col.key} className="space-y-2">
            <div className="flex items-center gap-2 px-1">
              <h3
                className="text-sm font-medium text-muted-foreground"
                id={`board-col-${col.key}`}
              >
                {col.label}
              </h3>
              <span className="text-xs text-muted-foreground">
                ({tasksByColumn[col.key]?.length ?? 0})
              </span>
            </div>
            <DroppableColumn columnKey={col.key}>
              {tasksByColumn[col.key]?.length === 0 ? (
                <p className="py-8 text-center text-xs text-muted-foreground">
                  No tasks
                </p>
              ) : (
                tasksByColumn[col.key]?.map((task) => (
                  <DraggableTaskCard
                    key={task.id}
                    task={task}
                    featureName={featureNameMap[task.feature_id]}
                    onSelectTask={onSelectTask}
                    onMove={handleMove}
                    movePending={moveTask.isPending}
                  />
                ))
              )}
            </DroppableColumn>
          </div>
        ))}
      </div>

      <DragOverlay>
        {activeTask && (
          <div className="rounded-lg border bg-card p-3 shadow-lg opacity-90">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium leading-tight">
                  {activeTask.title}
                </p>
                {featureNameMap[activeTask.feature_id] && (
                  <p className="mt-1 text-xs text-muted-foreground">
                    {featureNameMap[activeTask.feature_id]}
                  </p>
                )}
              </div>
              <PriorityDot priority={activeTask.priority} />
            </div>
            <div className="mt-2">
              <StatusBadge status={activeTask.status} />
            </div>
          </div>
        )}
      </DragOverlay>
    </DndContext>
  );
}
