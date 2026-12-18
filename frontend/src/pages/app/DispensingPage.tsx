import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileCheck2,
  Mail,
  MessageSquare,
  Plus,
  Send,
  ShieldAlert,
  Trash2,
  Upload,
} from 'lucide-react';
import { api, BatchItem } from '../../services/api';
import { StatusBadge } from '../../components/StatusBadge';
import { QrCodeCanvas } from '../../components/QrCodeCanvas';

interface CartLine {
  medicine_id: string;
  brand_name: string;
  schedule_code: string;
  unit_price: number;
  quantity: number;
  fefo_preview: Array<{ batch_number: string; exp_date: string; suggested_qty: number }>;
  shortfall: number;
}

export const DispensingPage: React.FC = () => {
  const [batches, setBatches] = useState<BatchItem[]>([]);
  const [selectedMedId, setSelectedMedId] = useState('');
  const [lines, setLines] = useState<CartLine[]>([]);
  const [patientName, setPatientName] = useState('');
  const [patientPhone, setPatientPhone] = useState('');
  const [patientEmail, setPatientEmail] = useState('');
  const [discount, setDiscount] = useState('0');

  // Schedule H1 prescription state
  const [prescriberName, setPrescriberName] = useState('');
  const [prescriberReg, setPrescriberReg] = useState('');
  const [prescriberAddress, setPrescriberAddress] = useState('');
  const [prescriptionId, setPrescriptionId] = useState<string | null>(null);
  const [prescriptionStatus, setPrescriptionStatus] = useState<'none' | 'pending' | 'verified'>('none');

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<any>(null);

  useEffect(() => {
    api.listInventory({ batch_status: 'verified' }).then((data) => {
      const eligible = data.filter((b) => !b.is_expired && b.on_hand_qty > 0);
      setBatches(eligible);
      if (eligible.length > 0) setSelectedMedId(eligible[0].medicine_id);
    });
  }, []);

  // Deduplicate medicines for dropdown
  const uniqueMedicines = Array.from(
    new Map(batches.map((b) => [b.medicine_id, b])).values()
  );

  const hasH1 = lines.some((l) => l.schedule_code === 'H1');
  const subtotal = lines.reduce((acc, l) => acc + l.unit_price * l.quantity, 0);
  const total = Math.max(0, subtotal - (Number(discount) || 0));

  const addLine = async () => {
    const med = uniqueMedicines.find((m) => m.medicine_id === selectedMedId);
    if (!med) return;
    const fefo = await api.getFefoSuggestion(med.medicine_id, 1);
    setLines((prev) => [
      ...prev,
      {
        medicine_id: med.medicine_id,
        brand_name: med.brand_name,
        schedule_code: med.schedule_code,
        unit_price: med.mrp,
        quantity: 1,
        fefo_preview: fefo.suggestions || [],
        shortfall: fefo.shortfall || 0,
      },
    ]);
  };

  const updateQty = async (idx: number, qty: number) => {
    const cleanQty = Math.max(1, qty);
    const medId = lines[idx].medicine_id;
    const fefo = await api.getFefoSuggestion(medId, cleanQty);
    setLines((prev) =>
      prev.map((l, i) =>
        i === idx
          ? { ...l, quantity: cleanQty, fefo_preview: fefo.suggestions || [], shortfall: fefo.shortfall || 0 }
          : l
      )
    );
  };

  const handleUploadPrescription = async (file: File) => {
    setError(null);
    if (!patientName || !prescriberName || !prescriberAddress) {
      setError('Fill in patient name, prescriber name, and prescriber address before uploading prescription.');
      return;
    }
    const fd = new FormData();
    fd.append('file', file);
    fd.append('patient_name', patientName);
    fd.append('patient_phone', patientPhone);
    fd.append('prescriber_name', prescriberName);
    fd.append('prescriber_reg_no', prescriberReg);
    fd.append('prescriber_address', prescriberAddress);
    try {
      const res = await api.uploadPrescription(fd);
      setPrescriptionId(res.prescription_id);
      setPrescriptionStatus('pending');
    } catch (err: any) {
      setError(err.message || 'Prescription upload failed.');
    }
  };

  const handleVerifyPrescription = async () => {
    if (!prescriptionId) return;
    setError(null);
    try {
      await api.verifyPrescription(prescriptionId, 'verified', 'Pharmacist verified prescription against billing line.');
      setPrescriptionStatus('verified');
    } catch (err: any) {
      setError(err.message || 'Verification failed.');
    }
  };

  const handleCompleteDispensing = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (lines.length === 0) {
      setError('Add at least one medicine to the bill.');
      return;
    }
    setSubmitting(true);
    try {
      const payload: Record<string, any> = {
        patient_name: patientName,
        patient_phone: patientPhone || null,
        patient_email: patientEmail || null,
        discount: Number(discount) || 0,
        items: lines.map((l) => ({ medicine_id: l.medicine_id, quantity: l.quantity })),
      };
      if (hasH1) {
        payload.h1_details = {
          prescription_id: prescriptionId,
          prescriber_name: prescriberName,
          prescriber_address: prescriberAddress,
          prescriber_reg_no: prescriberReg || null,
        };
      }
      const res = await api.createDispensing(payload);
      setReceipt(res);
      setLines([]);
      setPrescriptionId(null);
      setPrescriptionStatus('none');
    } catch (err: any) {
      setError(err.message || 'Dispensing failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-bold uppercase tracking-wider text-sky-600">Atomic Batch Allocation</p>
        <h1 className="text-2xl font-extrabold text-slate-900">Dispensing & Billing</h1>
        <p className="text-sm text-slate-500">
          FEFO automatically selects earliest eligible non-expired batches and issues a genuine bill-linked MEDI-ID QR.
        </p>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl bg-rose-50 p-3.5 text-xs font-medium text-rose-800 ring-1 ring-rose-200" role="alert">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleCompleteDispensing} className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-8">
          {/* Patient Details */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="text-base font-bold text-slate-900">1. Patient Information (Kept Private)</h2>
            <p className="text-xs text-slate-500">Stored securely for pharmacy records only; never shown on the public QR page.</p>
            <div className="mt-4 grid gap-4 sm:grid-cols-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700">Patient Name *</label>
                <input
                  required
                  value={patientName}
                  onChange={(e) => setPatientName(e.target.value)}
                  placeholder="e.g., Rahul Sharma"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Mobile Number (for SMS)</label>
                <input
                  value={patientPhone}
                  onChange={(e) => setPatientPhone(e.target.value)}
                  placeholder="+91 98765 43210"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Patient Email (for Digital Bill Link)</label>
                <input
                  type="email"
                  value={patientEmail}
                  onChange={(e) => setPatientEmail(e.target.value)}
                  placeholder="patient@example.com"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
            </div>
          </div>

          {/* Medicine Selection & FEFO Allocation */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="text-base font-bold text-slate-900">2. Medicines & FEFO Batch Allocation</h2>
            <div className="mt-4 flex flex-wrap gap-2.5">
              <select
                value={selectedMedId}
                onChange={(e) => setSelectedMedId(e.target.value)}
                className="flex-1 rounded-xl border border-slate-300 px-3 py-2.5 text-sm"
              >
                {uniqueMedicines.map((m) => (
                  <option key={m.medicine_id} value={m.medicine_id}>
                    {m.brand_name} ({m.schedule_code}) — ₹{m.mrp}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={addLine}
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-bold text-white hover:bg-slate-800"
              >
                <Plus className="h-4 w-4" /> Add Medicine
              </button>
            </div>

            <div className="mt-4 space-y-3">
              {lines.map((l, idx) => (
                <div key={`${l.medicine_id}-${idx}`} className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-900">{l.brand_name}</span>
                        <StatusBadge value={l.schedule_code} kind="schedule" />
                      </div>
                      <p className="mt-1 text-xs text-slate-600">
                        FEFO Allocation:{' '}
                        {l.fefo_preview.map((f) => `${f.batch_number} (EXP ${f.exp_date}) × ${f.suggested_qty}`).join(' + ')}
                      </p>
                      {l.shortfall > 0 && (
                        <p className="mt-1 text-xs font-bold text-rose-600">
                          Insufficient eligible stock (shortfall: {l.shortfall})
                        </p>
                      )}
                    </div>
                    <div className="flex items-center gap-3">
                      <input
                        type="number"
                        min="1"
                        value={l.quantity}
                        onChange={(e) => void updateQty(idx, Number(e.target.value))}
                        className="w-20 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm font-semibold"
                      />
                      <span className="w-20 text-right font-bold text-slate-900">
                        ₹{(l.unit_price * l.quantity).toFixed(2)}
                      </span>
                      <button
                        type="button"
                        onClick={() => setLines((prev) => prev.filter((_, i) => i !== idx))}
                        className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Schedule H1 Gate */}
          {hasH1 && (
            <div className="rounded-2xl border-2 border-rose-200 bg-rose-50/40 p-6">
              <div className="flex items-center gap-2 text-rose-700">
                <ShieldAlert className="h-5 w-5" />
                <h2 className="text-base font-bold">3. Schedule H1 Compliance & Prescription Verification</h2>
              </div>
              <p className="mt-1 text-xs text-rose-900/80">
                Mandatory under Drugs Rules Rule 65(3)(h). Records are retained in the dedicated H1 register for 3 years.
              </p>

              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-800">Prescriber (Doctor) Name *</label>
                  <input
                    required
                    value={prescriberName}
                    onChange={(e) => setPrescriberName(e.target.value)}
                    placeholder="Dr. Nisha Kulkarni"
                    className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-800">Registration No.</label>
                  <input
                    value={prescriberReg}
                    onChange={(e) => setPrescriberReg(e.target.value)}
                    placeholder="MH-2012-48516"
                    className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-slate-800">Clinic / Hospital Address *</label>
                  <input
                    required
                    value={prescriberAddress}
                    onChange={(e) => setPrescriberAddress(e.target.value)}
                    placeholder="Kulkarni Neuro Clinic, Pune"
                    className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-rose-200 bg-white p-4">
                <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-slate-300 px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50">
                  <Upload className="h-4 w-4 text-sky-600" />
                  Upload Prescription (JPG/PNG/PDF)
                  <input
                    type="file"
                    accept="image/*,.pdf"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) void handleUploadPrescription(f);
                    }}
                  />
                </label>

                {prescriptionStatus === 'pending' && (
                  <button
                    type="button"
                    onClick={handleVerifyPrescription}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-emerald-700"
                  >
                    <FileCheck2 className="h-4 w-4" />
                    Confirm Pharmacist Verification
                  </button>
                )}

                {prescriptionStatus === 'verified' && (
                  <span className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-700">
                    <CheckCircle2 className="h-4 w-4" />
                    Prescription Stored Privately & Pharmacist-Verified
                  </span>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Bill Summary */}
        <aside className="lg:col-span-4">
          <div className="sticky top-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <p className="text-xs font-bold uppercase tracking-wider text-slate-400">Bill Summary</p>
            <h2 className="mt-1 text-lg font-extrabold text-slate-900">Dispensing Draft</h2>

            <div className="mt-4 space-y-2 border-b border-slate-100 pb-4 text-sm">
              <div className="flex justify-between text-slate-600">
                <span>Subtotal</span>
                <span className="font-semibold text-slate-900">₹{subtotal.toFixed(2)}</span>
              </div>
              <div className="flex items-center justify-between text-slate-600">
                <span>Discount (₹)</span>
                <input
                  type="number"
                  min="0"
                  step="1"
                  value={discount}
                  onChange={(e) => setDiscount(e.target.value)}
                  className="w-24 rounded-lg border border-slate-200 px-2 py-1 text-right text-sm"
                />
              </div>
              <div className="flex justify-between pt-2 text-base font-extrabold text-slate-900">
                <span>Total Payable</span>
                <span>₹{total.toFixed(2)}</span>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting || lines.length === 0}
              className="mt-5 w-full rounded-xl bg-sky-600 px-4 py-3 text-sm font-bold text-white shadow-sm hover:bg-sky-700 disabled:opacity-50"
            >
              {submitting ? 'Committing Transaction...' : 'Complete Dispensing & Issue QR'}
            </button>
          </div>
        </aside>
      </form>

      {/* Success & Real Scannable QR Modal */}
      {receipt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-xs" role="dialog" aria-modal="true">
          <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl">
            <div className="text-center">
              <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-600" />
              <h2 className="mt-2 text-xl font-extrabold text-slate-900">Dispensing Complete</h2>
              <p className="text-xs text-slate-500">
                Invoice <strong className="font-mono">{receipt.invoice_number}</strong> • MEDI-ID{' '}
                <strong className="font-mono">{receipt.medi_id_code}</strong>
              </p>
            </div>

            <div className="mt-5">
              <QrCodeCanvas url={receipt.qr_url} label={receipt.medi_id_code} />
            </div>

            {/* Direct Patient Bill Link Delivery (Email / SMS / WhatsApp Backup) */}
            {(() => {
              const shareText = `Your MEDI-ID Digital Medicine Record (${receipt.medi_id_code}, Bill ${receipt.invoice_number}) is ready. View medicine details, pack photo, batch & expiry here: ${receipt.qr_url}`;
              const mailtoHref = `mailto:${encodeURIComponent(receipt.patient_email || '')}?subject=${encodeURIComponent(`Your MEDI-ID Digital Medicine Record (${receipt.medi_id_code})`)}&body=${encodeURIComponent(shareText)}`;
              const smsHref = `sms:${encodeURIComponent((receipt.patient_phone || '').replace(/\s+/g, ''))}?body=${encodeURIComponent(shareText)}`;
              const waDigits = (receipt.patient_phone || '').replace(/\D/g, '');
              const waHref = waDigits
                ? `https://wa.me/${waDigits}?text=${encodeURIComponent(shareText)}`
                : `https://wa.me/?text=${encodeURIComponent(shareText)}`;
              return (
                <div className="mt-4 rounded-xl border border-sky-200 bg-sky-50/70 p-4 text-xs">
                  <p className="font-bold text-slate-900">
                    Send Direct Bill Link to Patient (Backup if QR cannot be scanned)
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-600">
                    Opens the exact same digital medicine page as scanning the QR code.
                  </p>
                  {receipt.email_sent && (
                    <p className="mt-2 inline-flex items-center gap-1 rounded-md bg-emerald-100 px-2.5 py-1 text-[11px] font-bold text-emerald-800">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Automatically emailed to {receipt.patient_email}
                    </p>
                  )}
                  <div className="mt-3 flex flex-wrap gap-2">
                    <a
                      href={mailtoHref}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-2 text-xs font-bold text-white hover:bg-sky-700"
                    >
                      <Mail className="h-3.5 w-3.5" />
                      Send via Email
                    </a>
                    <a
                      href={smsHref}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-2 text-xs font-bold text-white hover:bg-slate-800"
                    >
                      <MessageSquare className="h-3.5 w-3.5" />
                      Send via SMS
                    </a>
                    <a
                      href={waHref}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-bold text-white hover:bg-emerald-700"
                    >
                      <Send className="h-3.5 w-3.5" />
                      WhatsApp
                    </a>
                  </div>
                </div>
              );
            })()}

            <div className="mt-4 rounded-xl bg-slate-50 p-3.5 text-xs">
              <p className="font-bold text-slate-700">Exact Batch Allocations Recorded:</p>
              <ul className="mt-1.5 space-y-1 text-slate-600">
                {receipt.allocations.map((a: any, i: number) => (
                  <li key={i}>
                    • <strong>{a.medicine}</strong> — Batch <span className="font-mono">{a.batch_number}</span> (EXP {a.exp_date}) × {a.allocated_qty}
                  </li>
                ))}
              </ul>
            </div>

            <button
              type="button"
              onClick={() => setReceipt(null)}
              className="mt-5 w-full rounded-xl bg-slate-900 py-2.5 text-sm font-bold text-white hover:bg-slate-800"
            >
              Done
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
