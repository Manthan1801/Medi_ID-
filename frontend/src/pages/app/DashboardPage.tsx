import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Camera,
  FileWarning,
  Package,
  QrCode,
  ShieldAlert,
  ShoppingBag,
} from 'lucide-react';
import { api } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { StatusBadge } from '../../components/StatusBadge';

export const DashboardPage: React.FC = () => {
  const { session } = useAuth();
  const [summary, setSummary] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .dashboardSummary()
      .then(setSummary)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const kpis = summary?.kpis || {};
  const recent = summary?.recent_invoices || [];

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="flex flex-col justify-between gap-4 rounded-2xl bg-gradient-to-r from-slate-900 via-slate-900 to-sky-950 p-6 text-white shadow-sm sm:flex-row sm:items-center">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-sky-300">
            {session?.organization_name || 'Pharmacy Workspace'}
          </p>
          <h1 className="mt-1 text-2xl font-extrabold tracking-tight">
            Welcome back, {session?.full_name}
          </h1>
          <p className="mt-1 text-sm text-slate-300">
            Live multi-tenant batch ledger, AI stock intake, and Schedule H1 traceability.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Link
            to="/app/inventory"
            className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-800 px-4 py-2.5 text-xs font-bold text-white hover:bg-slate-700"
          >
            <Camera className="h-4 w-4 text-teal-400" />
            AI Scan Stock
          </Link>
          <Link
            to="/app/dispensing"
            className="inline-flex items-center gap-2 rounded-xl bg-sky-500 px-4 py-2.5 text-xs font-bold text-slate-950 hover:bg-sky-400"
          >
            <ShoppingBag className="h-4 w-4" />
            New Dispensing
          </Link>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          {
            label: 'Saleable Units',
            value: loading ? '—' : kpis.total_saleable_units ?? 0,
            sub: `₹${(kpis.stock_value_inr ?? 0).toLocaleString()} inventory value`,
            icon: Package,
            tone: 'text-sky-600 bg-sky-50',
          },
          {
            label: 'Active MEDI-ID QRs',
            value: loading ? '—' : kpis.active_medi_id_qrs ?? 0,
            sub: `${kpis.total_invoices ?? 0} total invoices`,
            icon: QrCode,
            tone: 'text-teal-600 bg-teal-50',
          },
          {
            label: 'Schedule H1 Entries',
            value: loading ? '—' : kpis.h1_register_entries ?? 0,
            sub: '3-year statutory register',
            icon: ShieldAlert,
            tone: 'text-rose-600 bg-rose-50',
          },
          {
            label: 'Expiry & Quarantine Alerts',
            value: loading ? '—' : (kpis.near_expiry_batches ?? 0) + (kpis.expired_or_quarantined ?? 0),
            sub: `${kpis.near_expiry_batches ?? 0} near-expiry • ${kpis.expired_or_quarantined ?? 0} quarantined`,
            icon: AlertTriangle,
            tone: 'text-amber-600 bg-amber-50',
          },
        ].map((card) => (
          <div key={card.label} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold text-slate-500">{card.label}</p>
              <span className={`flex h-9 w-9 items-center justify-center rounded-xl ${card.tone}`}>
                <card.icon className="h-4 w-4" />
              </span>
            </div>
            <p className="mt-3 text-3xl font-extrabold text-slate-900">{card.value}</p>
            <p className="mt-1 text-xs text-slate-500">{card.sub}</p>
          </div>
        ))}
      </div>

      {/* Recent Transactions */}
      <div className="rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
          <div>
            <h2 className="text-base font-bold text-slate-900">Recent Dispensing Transactions</h2>
            <p className="text-xs text-slate-500">Live invoices committed with exact batch allocations</p>
          </div>
          <Link
            to="/app/records"
            className="inline-flex items-center gap-1 text-xs font-semibold text-sky-600 hover:text-sky-700"
          >
            View all QR records <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-6 py-3">Invoice</th>
                <th className="px-6 py-3">Patient</th>
                <th className="px-6 py-3">Medicines</th>
                <th className="px-6 py-3">Amount</th>
                <th className="px-6 py-3">Schedule</th>
                <th className="px-6 py-3">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {recent.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-10 text-center text-sm text-slate-500">
                    <FileWarning className="mx-auto mb-2 h-6 w-6 text-slate-400" />
                    No dispensing transactions yet. Start a dispensing bill to issue your first MEDI-ID QR.
                  </td>
                </tr>
              ) : (
                recent.map((inv: any) => (
                  <tr key={inv.id} className="hover:bg-slate-50">
                    <td className="px-6 py-3.5 font-mono text-xs font-bold text-slate-900">
                      {inv.invoice_number}
                    </td>
                    <td className="px-6 py-3.5 font-medium text-slate-800">{inv.patient_name}</td>
                    <td className="px-6 py-3.5 text-xs text-slate-600">{inv.medicines.join(', ')}</td>
                    <td className="px-6 py-3.5 font-semibold text-slate-900">₹{inv.total_amount.toFixed(2)}</td>
                    <td className="px-6 py-3.5">
                      <StatusBadge value={inv.has_h1 ? 'H1' : 'OTC'} kind="schedule" />
                    </td>
                    <td className="px-6 py-3.5 text-xs text-slate-500">
                      {new Date(inv.dispensed_at).toLocaleString()}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
