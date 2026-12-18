import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  Building2,
  Calendar,
  CheckCircle2,
  Info,
  Package,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { api, PublicMediIdData } from '../../services/api';
import { StatusBadge } from '../../components/StatusBadge';

export const PatientQrPage: React.FC = () => {
  const { token } = useParams<{ token: string }>();
  const [data, setData] = useState<PublicMediIdData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!token) return;
    setLoading(true);
    api
      .lookupPublicMediId(token)
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((err: Error) => {
        setError(err.message || 'Record not found or revoked.');
        setData(null);
      })
      .finally(() => setLoading(false));
  }, [token]);

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-8 sm:px-6">
      <div className="mx-auto max-w-xl">
        {/* Header */}
        <div className="flex items-center justify-between pb-6">
          <Link to="/" className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-600 font-extrabold text-white">
              +
            </span>
            <div>
              <span className="block text-sm font-extrabold text-slate-900">MEDI-ID</span>
              <span className="block text-[11px] text-slate-500">Digital Medicine Record</span>
            </div>
          </Link>
          {data && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Verified Dispensing
            </span>
          )}
        </div>

        {loading && (
          <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500 shadow-sm">
            Verifying MEDI-ID traceability record...
          </div>
        )}

        {error && !loading && (
          <div className="rounded-2xl border border-rose-200 bg-white p-8 text-center shadow-sm" role="alert">
            <ShieldAlert className="mx-auto h-10 w-10 text-rose-600" />
            <h1 className="mt-3 text-lg font-bold text-slate-900">Record Unavailable</h1>
            <p className="mt-2 text-sm text-slate-600">{error}</p>
            <Link
              to="/"
              className="mt-6 inline-block rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
            >
              Return to MEDI-ID Home
            </Link>
          </div>
        )}

        {data && !loading && (
          <main className="space-y-4">
            {/* Pharmacy & Dispensing Meta */}
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    MEDI-ID Reference
                  </p>
                  <p className="font-mono text-sm font-bold text-slate-900">{data.medi_id_code}</p>
                </div>
                <div className="text-right">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Dispensed On
                  </p>
                  <p className="text-xs font-semibold text-slate-700">
                    {new Date(data.dispensed_at).toLocaleString()}
                  </p>
                </div>
              </div>
              <div className="mt-3 flex items-center gap-2.5 text-sm text-slate-700">
                <Building2 className="h-4 w-4 text-sky-600" />
                <span className="font-semibold">{data.pharmacy_name}</span>
                {data.pharmacy_city && <span className="text-slate-500">• {data.pharmacy_city}</span>}
              </div>
              {data.pharmacy_phone && (
                <p className="mt-1 pl-6 text-xs text-slate-500">Contact: {data.pharmacy_phone}</p>
              )}
            </div>

            {/* Dispensed Medicines */}
            {data.medicines.map((med, idx) => (
              <article
                key={`${med.batch_number}-${idx}`}
                className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h1 className="text-xl font-extrabold text-slate-900">{med.brand_name}</h1>
                    {med.generic_name && (
                      <p className="text-sm font-medium text-sky-700">
                        {med.generic_name} {med.composition ? `• ${med.composition}` : ''}
                      </p>
                    )}
                    <p className="mt-0.5 text-xs text-slate-500">
                      {med.manufacturer_name || 'Verified Manufacturer'} • {med.pack_size}
                    </p>
                  </div>
                  <StatusBadge value={med.schedule_code} kind="schedule" />
                </div>

                {/* Visual Medicine Pack Photo for easy visual recognition */}
                {med.pack_image_url && (
                  <div className="mt-4 overflow-hidden rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                    <img
                      src={med.pack_image_url}
                      alt={`${med.brand_name} packaging photo for visual verification`}
                      className="mx-auto max-h-56 w-full rounded-lg object-contain bg-white"
                      loading="lazy"
                    />
                    <p className="mt-2 text-center text-[11px] font-medium text-slate-500">
                      Scanned Medicine Pack Photo — Visual Reference
                    </p>
                  </div>
                )}

                <div className="mt-5 grid grid-cols-2 gap-3 rounded-xl bg-slate-50 p-4 text-sm sm:grid-cols-3">
                  <div>
                    <span className="flex items-center gap-1 text-xs text-slate-500">
                      <Package className="h-3.5 w-3.5" /> Batch No.
                    </span>
                    <strong className="mt-0.5 block font-mono text-slate-900">{med.batch_number}</strong>
                  </div>
                  <div>
                    <span className="flex items-center gap-1 text-xs text-slate-500">
                      <Calendar className="h-3.5 w-3.5" /> Expiry
                    </span>
                    <strong className="mt-0.5 block text-slate-900">
                      {med.exp_raw || med.exp_date}
                    </strong>
                  </div>
                  <div>
                    <span className="text-xs text-slate-500">Quantity Dispensed</span>
                    <strong className="mt-0.5 block text-slate-900">{med.quantity_dispensed} units</strong>
                  </div>
                </div>

                {/* Schedule H1 Prescription & Side-Effects Advisory */}
                {(med.schedule_code === 'H1' || med.prescription_required_notice || med.side_effects_advisory) && (
                  <div className="mt-4 space-y-2 rounded-xl border-2 border-rose-200 bg-rose-50/80 p-4 text-xs leading-relaxed text-rose-950">
                    <div className="flex items-center gap-2 font-extrabold text-rose-800">
                      <ShieldAlert className="h-4 w-4 shrink-0" />
                      <span>Schedule H1 Prescription Medicine — Side-Effects &amp; Safety Warning</span>
                    </div>
                    {med.prescription_required_notice && <p>{med.prescription_required_notice}</p>}
                    {med.side_effects_advisory && (
                      <p className="rounded-lg bg-white/80 p-2.5 font-medium text-rose-900 ring-1 ring-rose-200">
                        {med.side_effects_advisory}
                      </p>
                    )}
                  </div>
                )}

                {(med.leaflet_summary || med.storage_instructions || med.warnings) && (
                  <div className="mt-4 space-y-2.5 border-t border-slate-100 pt-4 text-xs leading-relaxed text-slate-700">
                    {med.leaflet_summary && (
                      <p>
                        <strong className="text-slate-900">About this medicine: </strong>
                        {med.leaflet_summary}
                      </p>
                    )}
                    {med.storage_instructions && (
                      <p>
                        <strong className="text-slate-900">Storage: </strong>
                        {med.storage_instructions}
                      </p>
                    )}
                    {med.warnings && (
                      <div className="flex items-start gap-2 rounded-lg bg-amber-50 p-3 text-amber-900 ring-1 ring-amber-200">
                        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                        <span>{med.warnings}</span>
                      </div>
                    )}
                  </div>
                )}
              </article>
            ))}

            {/* Mandatory Traceability Disclaimer (Section 7.5) */}
            <div className="flex items-start gap-3 rounded-2xl border border-sky-200 bg-sky-50/80 p-4 text-xs leading-relaxed text-sky-950">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-700" />
              <div>
                <p className="font-bold">Important Traceability & Privacy Notice</p>
                <p className="mt-1">{data.traceability_notice}</p>
              </div>
            </div>

            <div className="flex items-center justify-center gap-1.5 pt-2 text-xs text-slate-400">
              <ShieldCheck className="h-3.5 w-3.5" />
              Powered by MEDI-ID • No personal patient data is displayed on this page.
            </div>
          </main>
        )}
      </div>
    </div>
  );
};
