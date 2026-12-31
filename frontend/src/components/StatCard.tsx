import type { ReactNode } from 'react';
import { Card } from './Card';

interface StatCardProps {
  label: string;
  value: string | number;
  subtitle?: string;
  icon?: ReactNode;
  accent?: 'slate' | 'indigo' | 'green' | 'amber' | 'red';
}

const ACCENT_RING: Record<NonNullable<StatCardProps['accent']>, string> = {
  slate: 'text-slate-900 dark:text-slate-100',
  indigo: 'text-indigo-600 dark:text-indigo-400',
  green: 'text-emerald-700 dark:text-emerald-400',
  amber: 'text-amber-700 dark:text-amber-400',
  red: 'text-red-700 dark:text-red-400',
};

export function StatCard({
  label,
  value,
  subtitle,
  icon,
  accent = 'slate',
}: StatCardProps) {
  return (
    <Card className="p-4 flex flex-col gap-1">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wide">
          {label}
        </span>
        {icon && <span className="text-slate-400 dark:text-slate-500">{icon}</span>}
      </div>
      <div className={`text-2xl font-bold tracking-tight ${ACCENT_RING[accent]}`}>{value}</div>
      {subtitle && (
        <span className="text-xs text-slate-500 dark:text-slate-400">{subtitle}</span>
      )}
    </Card>
  );
}
