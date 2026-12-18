import React from 'react';
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';

interface StatusBadgeProps {
  value: string;
  kind?: 'status' | 'schedule' | 'compliance';
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({ value, kind = 'status' }) => {
  const v = value.toLowerCase();

  if (kind === 'schedule') {
    if (v === 'h1' || v === 'schedule h1') {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2.5 py-0.5 text-xs font-semibold text-rose-700 ring-1 ring-rose-200">
          <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
          Schedule H1
        </span>
      );
    }
    if (v === 'h' || v === 'schedule h') {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-800 ring-1 ring-amber-200">
          <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
          Schedule H
        </span>
      );
    }
    if (v === 'otc') {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200">
          <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
          OTC
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700 ring-1 ring-slate-200">
        <Clock className="h-3.5 w-3.5" aria-hidden="true" />
        Unverified
      </span>
    );
  }

  if (['verified', 'active', 'compliant', 'candidate'].includes(v)) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200">
        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
        {value}
      </span>
    );
  }

  if (['needs_review', 'needs review', 'pending', 'unresolved', 'near expiry'].includes(v)) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-800 ring-1 ring-amber-200">
        <Clock className="h-3.5 w-3.5" aria-hidden="true" />
        {value.replace('_', ' ')}
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2.5 py-0.5 text-xs font-semibold text-rose-700 ring-1 ring-rose-200">
      <Ban className="h-3.5 w-3.5" aria-hidden="true" />
      {value.replace('_', ' ')}
    </span>
  );
};
