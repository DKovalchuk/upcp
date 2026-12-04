import { Badge } from '@/components/ui/badge';
import { STATUS_COLORS } from '@/lib/constants';
import { statusLabel } from '@/lib/task-status';

interface StatusBadgeProps {
  status: string;
  showDot?: boolean;
  size?: 'sm' | 'default';
}

const PROJECT_STATUS_LABELS: Record<string, string> = {
  active: 'Active',
  paused: 'Paused',
  archived: 'Archived',
};

const STATUS_LABELS: Record<string, string> = {
  ...PROJECT_STATUS_LABELS,
  backlog: statusLabel('backlog'),
  'in-progress': statusLabel('in_progress'),
  in_progress: statusLabel('in_progress'),
  claimed: statusLabel('claimed'),
  blocked: statusLabel('blocked'),
  done: statusLabel('done'),
  cancelled: statusLabel('cancelled'),
  ready: statusLabel('ready'),
  needs_clarification: statusLabel('needs_clarification'),
  ready_for_review: statusLabel('ready_for_review'),
  changes_requested: statusLabel('changes_requested'),
  review: statusLabel('review'),
};

export function StatusBadge({ status, showDot = true, size = 'default' }: StatusBadgeProps) {
  const colors = STATUS_COLORS[status] || STATUS_COLORS.backlog;
  const label = STATUS_LABELS[status] || status;

  return (
    <Badge
      variant="outline"
      className={`${colors.bg} ${colors.text} border-transparent gap-1.5 ${size === 'sm' ? 'h-4 px-1.5 text-[10px]' : ''}`}
    >
      {showDot && (
        <span className={`inline-block h-1.5 w-1.5 rounded-full ${colors.dot}`} />
      )}
      {label}
    </Badge>
  );
}
