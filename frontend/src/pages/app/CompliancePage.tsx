import React, { useEffect, useState } from 'react';
import { Download, FileCheck2, Printer, ShieldCheck } from 'lucide-react';
import { api } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { StatusBadge } from '../../components/StatusBadge';

export const CompliancePage: React.FC = () => {
  const { session } = useAuth();
  const isRegulator = session?.role === 'regulator';

  const [grants, setGrants] = useState<any[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState<string>('');
  const [registerRows, setRegisterRows] = useState<any[]>([]);
  const [reports, setReports] = useState<any[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [activeReport, setActiveReport] = useState<any>(null);
  const [dateFrom, setDateFrom] = useState('2026-01-01');
  const [dateTo, setDateTo] = useState('2027-12-31');
  const [generating, setGenerating] = useState(false);

  useEffect(() => {
    api.listRegulatoryGrants().then((g) => {
      setGrants(g);
      if (isRegulator && g.length > 0) {
        setSelectedOrgId(g[0].organization_id);
      }
    }).catch(() => {});
  }, [isRegulator]);

  const loadData = (orgId?: string) => {
    api.getH1Register({ organization_id: orgId || undefined }).then(setRegisterRows).catch(() => {});
    api.listReports(orgId || undefined).then(setReports).catch(() => {});
    api.listAuditLog(orgId || undefined).then(setAuditLogs).catch(() => {});
  };

  useEffect(() => {
    if (!isRegulator || selectedOrgId) {
      loadData(selectedOrgId || undefined);
    }
  }, [isRegulator, selectedOrgId]);

  const handleGenerateReport = async () => {
    setGenerating(true);
    try {
      const rep = await api.createReport({
        organization_id: selectedOrgId || null,
        date_from: dateFrom,
        date_to: dateTo,
      });
      setActiveReport(rep);
      loadData(selectedOrgId || undefined);
    } finally {
      setGenerating(false);
    }
  };

  const exportCsv = (rep: any) => {
    const rows = rep?.snapshot?.rows || [];
    const header =
      'S.No.,Name and address of the Prescriber,Name of the Patient,Name of the medicine dispensed,Quantity of the medicine dispensed,Registration number of the patient and date,Batch No.,Compliance Status,Retention Until\n';
    const body = rows
      .map((r: any, idx: number) => {
        const prescriberFull = [
          r.prescriber_name,
          r.prescriber_reg_no ? `(Reg: ${r.prescriber_reg_no})` : '',
          r.prescriber_address || '',
        ]
          .filter(Boolean)
          .join(', ');
        const regAndDate = `${r.patient_reg_no || r.invoice_number || ''} / ${
          r.dispensed_at ? new Date(r.dispensed_at).toLocaleDateString('en-IN') : ''
        }`;
        return [
          idx + 1,
          prescriberFull,
          r.patient_ref,
          r.drug_name,
          r.quantity_supplied,
          regAndDate,
          r.batch_number,
          r.compliance_status,
          r.retention_until,
        ]
          .map((v) => `"${String(v ?? '').replaceAll('"', '""')}"`)
          .join(',');
      })
      .join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([header + body], { type: 'text/csv' }));
    a.download = `${rep.report_code}_Schedule_H1_Register.csv`;
    a.click();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-wider text-sky-600">
            {isRegulator ? 'Scoped Regulatory Oversight' : 'Drugs Rules Rule 65(3)(h)'}
          </p>
          <h1 className="text-2xl font-extrabold text-slate-900">
            Schedule H1 Register & Compliance Reports
          </h1>
          <p className="text-sm text-slate-500">
            Every view and report generation is permission-checked and appended to the immutable audit trail.
          </p>
        </div>
        {isRegulator && grants.length > 0 && (
          <select
            value={selectedOrgId}
            onChange={(e) => setSelectedOrgId(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm font-semibold"
          >
            {grants.map((g) => (
              <option key={g.id} value={g.organization_id}>
                {g.organization_name} ({g.licence_number})
              </option>
            ))}
          </select>
        )}
      </div>

      {/* Report Generator */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm no-print">
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-600">Date From</label>
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="mt-1 rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600">Date To</label>
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="mt-1 rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <button
            type="button"
            disabled={generating}
            onClick={handleGenerateReport}
            className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-5 py-2.5 text-sm font-bold text-white hover:bg-sky-700 disabled:opacity-60"
          >
            <FileCheck2 className="h-4 w-4" />
            {generating ? 'Generating Snapshot...' : 'Generate SHA-256 Compliance Report'}
          </button>
        </div>
      </div>

      {/* Active Report Snapshot — Official G.S.R. 588(E) Schedule H1 Register Format */}
      {activeReport && (
        <div className="rounded-2xl border border-slate-300 bg-white p-6 shadow-sm sm:p-8">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 pb-4 no-print">
            <div>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-700 ring-1 ring-emerald-200">
                <ShieldCheck className="h-3.5 w-3.5" /> SHA-256 Snapshot Verified
              </span>
              <p className="mt-1.5 font-mono text-[11px] text-slate-500 break-all">
                Report {activeReport.report_code} • SHA-256: {activeReport.sha256_digest}
              </p>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => exportCsv(activeReport)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" /> Export CSV
              </button>
              <button
                type="button"
                onClick={() => window.print()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3 py-2 text-xs font-semibold text-white hover:bg-slate-800"
              >
                <Printer className="h-3.5 w-3.5" /> Print / Save PDF
              </button>
            </div>
          </div>

          {/* Statutory Preamble & Header */}
          <div className="mt-5 space-y-3 text-slate-900">
            <p className="text-xs leading-relaxed text-slate-700">
              The supply of Schedule H1 specified medicines shall be recorded in a separate register at the time of the
              supply, giving the name and address of the prescriber, the name of the patient, the name of the medicine
              and the quantity supplied. Such records shall be maintained for three years and be open for inspection.
            </p>

            <div className="pt-1 text-center">
              <h2 className="text-base font-extrabold underline decoration-slate-800 underline-offset-4">
                Register format for the Schedule H1 Medicines
              </h2>
              <p className="mt-1 text-xs font-bold text-slate-800">
                Gazette Notification Vide G.S.R 588(E), Dated 30th August 2013
              </p>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs">
              <div>
                <span className="font-bold">{activeReport.snapshot?.pharmacy?.name || session?.organization_name}</span>
                {activeReport.snapshot?.pharmacy?.licence_number && (
                  <span className="ml-2 text-slate-600">
                    • Licence: <span className="font-mono font-semibold">{activeReport.snapshot.pharmacy.licence_number}</span>
                  </span>
                )}
              </div>
              <div className="text-slate-600">
                Period: <strong>{activeReport.snapshot?.period?.from}</strong> to{' '}
                <strong>{activeReport.snapshot?.period?.to}</strong> • Records:{' '}
                <strong>{activeReport.record_count}</strong> (Exceptions: <strong>{activeReport.exception_count}</strong>)
              </div>
            </div>

            {/* Exact 6-Column G.S.R 588(E) Statutory Table */}
            <div className="overflow-x-auto pt-2">
              <table className="w-full border-collapse border border-slate-800 text-left text-xs">
                <thead>
                  <tr className="bg-[#c5e0b4] text-center font-bold text-slate-950">
                    <th className="border border-slate-800 px-3 py-2.5 w-14">S.No.</th>
                    <th className="border border-slate-800 px-3 py-2.5">
                      Name and address of the Prescriber
                    </th>
                    <th className="border border-slate-800 px-3 py-2.5">
                      Name of the Patient
                    </th>
                    <th className="border border-slate-800 px-3 py-2.5">
                      Name of the medicine dispensed
                    </th>
                    <th className="border border-slate-800 px-3 py-2.5 w-28">
                      Quantity of the medicine dispensed
                    </th>
                    <th className="border border-slate-800 px-3 py-2.5">
                      Registration number of the patient and date
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {(activeReport.snapshot?.rows || []).length === 0 ? (
                    <tr>
                      <td colSpan={6} className="border border-slate-800 px-4 py-6 text-center text-slate-500">
                        No Schedule H1 dispensing entries recorded in the selected period.
                      </td>
                    </tr>
                  ) : (
                    (activeReport.snapshot?.rows || []).map((r: any, idx: number) => (
                      <tr key={r.register_id || idx} className="align-top">
                        <td className="border border-slate-800 px-3 py-2.5 text-center font-semibold">
                          {idx + 1}
                        </td>
                        <td className="border border-slate-800 px-3 py-2.5">
                          <p className="font-semibold text-slate-900">{r.prescriber_name}</p>
                          {r.prescriber_reg_no && (
                            <p className="text-[11px] text-slate-600">Reg. No.: {r.prescriber_reg_no}</p>
                          )}
                          {r.prescriber_address && (
                            <p className="text-[11px] text-slate-700">{r.prescriber_address}</p>
                          )}
                        </td>
                        <td className="border border-slate-800 px-3 py-2.5 font-medium text-slate-900">
                          {r.patient_ref}
                        </td>
                        <td className="border border-slate-800 px-3 py-2.5">
                          <p className="font-semibold text-slate-900">{r.drug_name}</p>
                          {r.batch_number && (
                            <p className="font-mono text-[11px] text-slate-600">Batch: {r.batch_number}</p>
                          )}
                        </td>
                        <td className="border border-slate-800 px-3 py-2.5 text-center font-bold text-slate-900">
                          {r.quantity_supplied}
                        </td>
                        <td className="border border-slate-800 px-3 py-2.5">
                          <p className="font-mono font-semibold text-slate-900">
                            {r.patient_reg_no || r.invoice_number}
                          </p>
                          <p className="text-[11px] text-slate-600">
                            {r.dispensed_at ? new Date(r.dispensed_at).toLocaleDateString('en-IN') : '—'}
                          </p>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {/* Statutory Retention & Sign-off Footer */}
            <div className="mt-6 flex flex-wrap items-end justify-between gap-4 border-t border-slate-200 pt-4 text-[11px] text-slate-600">
              <div>
                <p>
                  <strong>Report Code:</strong> <span className="font-mono">{activeReport.report_code}</span> •{' '}
                  <strong>Generated By:</strong> {activeReport.snapshot?.generated_by} ({activeReport.snapshot?.generated_role})
                </p>
                <p className="mt-0.5 font-mono text-[10px] text-slate-500">
                  Integrity Digest (SHA-256): {activeReport.sha256_digest}
                </p>
              </div>
              <div className="text-right">
                <p className="font-semibold text-slate-800">Full Name / Designation &amp; Signature of Registered Pharmacist</p>
                <p className="mt-4 border-t border-slate-400 pt-1 text-[10px] text-slate-500">
                  Statutory Retention: Minimum 3 Years (Drugs Rules Rule 65(3)(h))
                </p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Saved Reports History */}
      {reports.length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm no-print">
          <h2 className="text-sm font-bold text-slate-900">Previous Compliance Report Snapshots</h2>
          <div className="mt-3 flex flex-wrap gap-2">
            {reports.slice(0, 8).map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => setActiveReport(r)}
                className={`rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                  activeReport?.id === r.id
                    ? 'border-sky-500 bg-sky-50 text-sky-800'
                    : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
                }`}
              >
                <span className="font-mono">{r.report_code}</span> ({r.record_count} rows)
              </button>
            ))}
          </div>
        </div>
      )}

      {/* H1 Register Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-100 px-6 py-4">
          <h2 className="text-base font-bold text-slate-900">Schedule H1 Dispensing Register</h2>
          <p className="text-xs text-slate-500">
            {isRegulator
              ? 'Patient names are privacy-minimised to opaque references for standard regulatory inspection.'
              : 'Dedicated 3-year statutory register per Drugs Rules Rule 65(3)(h).'}
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-5 py-3">Invoice</th>
                <th className="px-5 py-3">Drug & Batch</th>
                <th className="px-5 py-3">Qty</th>
                <th className="px-5 py-3">Patient</th>
                <th className="px-5 py-3">Prescriber</th>
                <th className="px-5 py-3">Status</th>
                <th className="px-5 py-3">Retain Until</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {registerRows.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-5 py-8 text-center text-slate-500">
                    No Schedule H1 entries recorded yet.
                  </td>
                </tr>
              ) : (
                registerRows.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3 font-mono text-xs font-bold">{row.invoice_number}</td>
                    <td className="px-5 py-3">
                      <p className="font-semibold text-slate-900">{row.drug_name}</p>
                      <p className="font-mono text-xs text-slate-500">{row.batch_number}</p>
                    </td>
                    <td className="px-5 py-3 font-bold">{row.quantity_supplied}</td>
                    <td className="px-5 py-3 text-xs font-medium text-slate-700">{row.patient_ref}</td>
                    <td className="px-5 py-3 text-xs">
                      <p className="font-semibold text-slate-900">{row.prescriber_name}</p>
                      <p className="text-slate-500">{row.prescriber_address}</p>
                    </td>
                    <td className="px-5 py-3">
                      <StatusBadge value={row.compliance_status} kind="compliance" />
                    </td>
                    <td className="px-5 py-3 font-mono text-xs text-slate-600">{row.retention_until}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Audit Log */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm no-print">
        <div className="border-b border-slate-100 px-6 py-4">
          <h2 className="text-base font-bold text-slate-900">Append-Only Audit Trail</h2>
        </div>
        <div className="divide-y divide-slate-100 px-6">
          {auditLogs.slice(0, 12).map((evt) => (
            <div key={evt.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-xs">
              <div>
                <span className="font-mono font-bold text-slate-800">{evt.action}</span>
                <span className="ml-2 text-slate-500">
                  ({evt.object_type} • role: {evt.actor_role})
                </span>
              </div>
              <span className="text-slate-400">{new Date(evt.created_at).toLocaleString()}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
