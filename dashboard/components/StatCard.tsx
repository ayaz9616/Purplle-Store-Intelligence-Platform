'use client';

import { ReactNode } from 'react';

type StatTone = 'default' | 'good' | 'warn' | 'critical';

export function StatCard({
  label,
  value,
  unit,
  tone = 'default',
  icon,
  trend,
  subtitle,
}: {
  label: string;
  value: string;
  unit?: string;
  tone?: StatTone;
  icon?: ReactNode;
  trend?: { label: string; direction: 'up' | 'down' | 'flat' };
  subtitle?: string;
}) {
  return (
    <div className={`stat-card card ${tone}`}>
      <div className="stat-card-head">
        <div>
          <p className="stat-label">{label}</p>
          <p className="stat-value">
            {value}
            {unit && <span className="stat-unit">{unit}</span>}
          </p>
        </div>
        {icon && <div className="stat-icon">{icon}</div>}
      </div>
      <div className="stat-card-foot">
        {trend && (
          <span className={`trend-badge ${trend.direction}`}>
            <span className="trend-arrow" aria-hidden="true">
              {trend.direction === 'up' ? '^' : trend.direction === 'down' ? 'v' : '-'}
            </span>
            {trend.label}
          </span>
        )}
        {subtitle && <span className="stat-subtitle">{subtitle}</span>}
      </div>
    </div>
  );
}
