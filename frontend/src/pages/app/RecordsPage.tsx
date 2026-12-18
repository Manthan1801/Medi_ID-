import React, { useEffect, useState } from 'react';
import { Ban, QrCode } from 'lucide-react';
import { api } from '../../services/api';
import { StatusBadge } from '../../components/StatusBadge';

export const RecordsPage: React.FC = () => {
  const [records, setRecords] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    api
      .listMediIdRecords()
      .then(setRecords)
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleRevoke = async (id: string) => {
    const reason = window.prompt('Reason for revoking this QR token (e.g., bill misprinted):', 'Misprinted bill');
    if (!reason || reason.trim().length < 3) return;
    await api.revokeMediId(id, reason.trim());
    load();
  };

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-bold uppercase tracking-wider text-sky-600">Dispensing Traceability</p>
        <h1 className="text-2xl font-extrabold text-slate-900">MEDI-ID QR Records</h1>
        <p className="text-sm text-slate-500">
          Every issued bill QR is backed by exact batch allocations and can be revoked immediately if exposed or misprinted.
        </p>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-5 py-3.5">MEDI-ID Code</th>
                <th className="px-5 py-3.5">Invoice</th>
                <th className="px-5 py-3.5">Patient (Private)</th>
                <th className="px-5 py-3.5">Allocated Batches</th>
                <th className="px-5 py-3.5">Scans</th>
                <th className="px-5 py-3.5">QR Status</th>
                <th className="px-5 py-3.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-5 py-8 text-center text-slate-500">Loading MEDI-ID records...</td>
                </tr>
              ) : records.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-5 py-10 text-center text-slate-500">
                    <QrCode className="mx-auto mb-2 h-6 w-6 text-slate-400" />
                    No MEDI-ID records issued yet. Complete a dispensing bill to generate a live QR record.
                  </td>
                </tr>
              ) : (
                records.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3.5 font-mono text-xs font-bold text-slate-900">{r.medi_id_code}</td>
                    <td className="px-5 py-3.5 font-mono text-xs text-slate-700">{r.invoice_number}</td>
                    <td className="px-5 py-3.5 font-medium text-slate-800">{r.patient_name}</td>
                    <td className="px-5 py-3.5 text-xs text-slate-600">
                      {r.medicines.map((m: any, i: number) => (
                        <div key={i}>
                          <strong>{m.brand_name}</strong> ({m.batch_number} × {m.qty})
                        </div>
                      ))}
                    </td>
                    <td className="px-5 py-3.5 font-semibold text-slate-700">{r.scan_count}</td>
                    <td className="px-5 py-3.5">
                      <StatusBadge value={r.status} />
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      {r.status === 'active' && (
                        <button
                          type="button"
                          onClick={() => handleRevoke(r.id)}
                          className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                        >
                          <Ban className="h-3.5 w-3.5" /> Revoke QR
                        </button>
                      )}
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
