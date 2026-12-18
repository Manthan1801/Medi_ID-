import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Ban,
  Camera,
  CheckCircle2,
  Search,
  Sparkles,
  Upload,
  X,
} from 'lucide-react';
import { api, BatchItem, OcrJobResponse } from '../../services/api';
import { StatusBadge } from '../../components/StatusBadge';

export const InventoryOcrPage: React.FC = () => {
  const [batches, setBatches] = useState<BatchItem[]>([]);
  const [query, setQuery] = useState('');
  const [scheduleFilter, setScheduleFilter] = useState('ALL');
  const [loading, setLoading] = useState(true);

  // OCR Scan / Review Modal state
  const [scanOpen, setScanOpen] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [ocrJob, setOcrJob] = useState<OcrJobResponse | null>(null);
  const [scanError, setScanError] = useState<string | null>(null);
  const [cameraActive, setCameraActive] = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const scanAbortRef = useRef<AbortController | null>(null);

  // Pharmacist Confirmation Form state
  const [brandName, setBrandName] = useState('');
  const [genericName, setGenericName] = useState('');
  const [manufacturer, setManufacturer] = useState('');
  const [batchNumber, setBatchNumber] = useState('');
  const [mfgRaw, setMfgRaw] = useState('');
  const [expRaw, setExpRaw] = useState('');
  const [mrp, setMrp] = useState('0');
  const [packSize, setPackSize] = useState('10 tablets');
  const [quantity, setQuantity] = useState('50');
  const [scheduleOverride, setScheduleOverride] = useState('');
  const [quarantineIfExpired, setQuarantineIfExpired] = useState(false);
  const [saving, setSaving] = useState(false);

  const loadInventory = () => {
    setLoading(true);
    api
      .listInventory({ q: query, schedule: scheduleFilter })
      .then(setBatches)
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadInventory();
  }, [scheduleFilter]);

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
  };

  const closeModal = () => {
    scanAbortRef.current?.abort();
    stopCamera();
    setScanOpen(false);
    setOcrJob(null);
    setScanError(null);
  };

  const openCamera = async () => {
    setScanError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' },
      });
      streamRef.current = stream;
      setCameraActive(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play();
        }
      }, 50);
    } catch {
      setScanError(
        'Camera access is blocked or unavailable. Upload a medicine packaging photo instead, or enable camera permission in your browser.'
      );
    }
  };

  const captureFromCamera = () => {
    if (!videoRef.current) return;
    const canvas = document.createElement('canvas');
    canvas.width = videoRef.current.videoWidth || 640;
    canvas.height = videoRef.current.videoHeight || 480;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(videoRef.current, 0, 0, canvas.width, canvas.height);
    stopCamera();
    canvas.toBlob(
      (blob) => {
        if (blob) {
          const file = new File([blob], 'webcam-capture.jpg', { type: 'image/jpeg' });
          void runScan(file);
        }
      },
      'image/jpeg',
      0.92
    );
  };

  const runScan = async (file: File) => {
    scanAbortRef.current?.abort();
    const controller = new AbortController();
    scanAbortRef.current = controller;
    setScanning(true);
    setScanError(null);
    setOcrJob(null);
    try {
      const res = await api.scanMedicinePack(file, controller.signal);
      setOcrJob(res);
      setBrandName(String(res.fields.medicine_name?.value || ''));
      setGenericName(String(res.fields.generic_name?.value || ''));
      setManufacturer(String(res.fields.manufacturer_name?.value || ''));
      setBatchNumber(String(res.fields.batch_number?.value || ''));
      setMfgRaw(String(res.fields.manufacturing_date?.raw_text || ''));
      setExpRaw(String(res.fields.expiry_date?.raw_text || ''));
      setMrp(String(res.fields.mrp?.value ?? ''));
      setPackSize(String(res.fields.pack_size?.value || '10 tablets'));
      setQuantity('50');
      setScheduleOverride(res.schedule_preview.verified ? '' : 'OTC');
      setQuarantineIfExpired(res.validation_issues.includes('expiry_date_in_past'));
    } catch (err: any) {
      if (err?.name === 'AbortError') {
        setScanError('Scan timed out or was cancelled. Please retake a clearer photo or enter fields manually.');
      } else {
        setScanError(err.message || 'OCR scan failed.');
      }
    } finally {
      setScanning(false);
    }
  };

  const handleConfirmBatch = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setScanError(null);
    try {
      const payload = {
        brand_name: brandName,
        generic_name: genericName || null,
        manufacturer_name: manufacturer,
        batch_number: batchNumber,
        mfg_raw: mfgRaw,
        exp_raw: expRaw,
        mrp: Number(mrp) || 0,
        pack_size: packSize,
        quantity: Number(quantity) || 1,
        schedule_override: scheduleOverride || null,
        quarantine_if_expired: quarantineIfExpired,
      };
      if (ocrJob) {
        await api.confirmOcrBatch(ocrJob.job_id, payload);
      } else {
        await api.createManualBatch(payload);
      }
      closeModal();
      loadInventory();
    } catch (err: any) {
      setScanError(err.message || 'Could not save batch.');
    } finally {
      setSaving(false);
    }
  };

  const handleQuarantine = async (batchId: string) => {
    const reason = window.prompt('Enter reason for quarantining this batch:', 'Damaged or expired pack');
    if (!reason || reason.trim().length < 3) return;
    await api.quarantineBatch(batchId, reason.trim());
    loadInventory();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <p className="text-xs font-bold uppercase tracking-wider text-sky-600">Batch-Level Stock Ledger</p>
          <h1 className="text-2xl font-extrabold text-slate-900">Inventory & AI Stock Intake</h1>
          <p className="text-sm text-slate-500">
            Products and batches remain distinct. Every OCR scan requires pharmacist verification before commit.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <button
            type="button"
            onClick={() => {
              setOcrJob(null);
              setScanOpen(true);
            }}
            className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-4 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-sky-700"
          >
            <Camera className="h-4 w-4" />
            AI Scan / Upload Pack
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && loadInventory()}
            placeholder="Search brand, generic, batch number, or manufacturer..."
            className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2 pl-9 pr-3 text-sm"
          />
        </div>
        <select
          value={scheduleFilter}
          onChange={(e) => setScheduleFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm font-medium text-slate-700"
        >
          <option value="ALL">All Schedules</option>
          <option value="H1">Schedule H1</option>
          <option value="H">Schedule H</option>
          <option value="OTC">OTC</option>
        </select>
        <button
          type="button"
          onClick={loadInventory}
          className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
        >
          Search
        </button>
      </div>

      {/* Batch Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-5 py-3.5">Medicine / Product</th>
                <th className="px-5 py-3.5">Batch No.</th>
                <th className="px-5 py-3.5">MFG / Expiry</th>
                <th className="px-5 py-3.5">On Hand</th>
                <th className="px-5 py-3.5">MRP</th>
                <th className="px-5 py-3.5">Schedule</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-5 py-8 text-center text-slate-500">
                    Loading batch ledger...
                  </td>
                </tr>
              ) : batches.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-5 py-8 text-center text-slate-500">
                    No batches found. Use "AI Scan / Upload Pack" to receive stock.
                  </td>
                </tr>
              ) : (
                batches.map((b) => (
                  <tr key={b.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3.5">
                      <p className="font-bold text-slate-900">{b.brand_name}</p>
                      <p className="text-xs text-slate-500">
                        {b.generic_name || '—'} • {b.manufacturer_name || 'Manufacturer'}
                      </p>
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs font-semibold text-slate-800">
                      {b.batch_number}
                    </td>
                    <td className="px-5 py-3.5 text-xs">
                      <span className="block text-slate-500">MFG {b.mfg_raw || '—'}</span>
                      <span className={`font-semibold ${b.is_expired ? 'text-rose-600' : b.is_near_expiry ? 'text-amber-700' : 'text-slate-800'}`}>
                        EXP {b.exp_raw || b.exp_date}
                      </span>
                    </td>
                    <td className="px-5 py-3.5 font-bold text-slate-900">{b.on_hand_qty}</td>
                    <td className="px-5 py-3.5 font-medium text-slate-700">₹{b.mrp.toFixed(2)}</td>
                    <td className="px-5 py-3.5">
                      <StatusBadge value={b.schedule_code} kind="schedule" />
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge value={b.is_expired ? 'Expired' : b.status} />
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      {b.status === 'verified' && (
                        <button
                          type="button"
                          onClick={() => handleQuarantine(b.id)}
                          className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                        >
                          <Ban className="h-3.5 w-3.5" /> Quarantine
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

      {/* AI Scan & Pharmacist Review Modal */}
      {scanOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
          aria-labelledby="ocr-modal-title"
        >
          <div className="max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-2xl bg-white shadow-2xl">
            <div className="sticky top-0 z-10 flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
              <div>
                <h2 id="ocr-modal-title" className="text-lg font-extrabold text-slate-900">
                  Scan Medicine Packaging & Verify Batch
                </h2>
              </div>
              <button
                type="button"
                onClick={closeModal}
                aria-label="Close modal"
                className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="space-y-6 p-6">
              {scanError && (
                <div className="flex items-start gap-2 rounded-xl bg-rose-50 p-3.5 text-xs font-medium text-rose-800 ring-1 ring-rose-200" role="alert">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{scanError}</span>
                </div>
              )}

              {/* Step 1: Capture or Upload */}
              <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 p-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-sm font-bold text-slate-900">1. Capture or upload one medicine pack</p>
                    <p className="text-xs text-slate-500">
                      Keep text flat, avoid foil glare, and ensure batch/expiry dates are well lit.
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2.5">
                    {!cameraActive ? (
                      <button
                        type="button"
                        onClick={openCamera}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-100"
                      >
                        <Camera className="h-4 w-4 text-sky-600" />
                        Open Webcam
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={captureFromCamera}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-emerald-700"
                      >
                        Capture Frame
                      </button>
                    )}
                    <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-sky-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-sky-700">
                      <Upload className="h-4 w-4" />
                      Upload Image
                      <input
                        type="file"
                        accept="image/jpeg,image/png,image/webp"
                        className="hidden"
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          e.target.value = '';
                          if (f) void runScan(f);
                        }}
                      />
                    </label>
                  </div>
                </div>

                {cameraActive && (
                  <div className="relative mt-4 overflow-hidden rounded-xl bg-black">
                    <video ref={videoRef} className="mx-auto max-h-72 w-full object-contain" muted playsInline />
                    <div className="pointer-events-none absolute inset-6 rounded-xl border-2 border-dashed border-sky-400/80" />
                  </div>
                )}

                {scanning && (
                  <div className="mt-4 flex items-center justify-between gap-2 text-xs font-semibold text-sky-700" aria-live="polite">
                    <div className="flex items-center gap-2">
                      <Sparkles className="h-4 w-4 animate-spin" />
                      Running OpenCV quality gate, QR/barcode decode, and adaptive OCR inference...
                    </div>
                    <button
                      type="button"
                      onClick={() => scanAbortRef.current?.abort()}
                      className="rounded-lg border border-sky-300 bg-white px-2.5 py-1 text-[11px] font-bold text-sky-800 hover:bg-sky-50"
                    >
                      Cancel
                    </button>
                  </div>
                )}
              </div>

              {/* Step 2: OCR Evidence & Telemetry */}
              {ocrJob && (
                <div className="space-y-4 rounded-2xl border border-sky-200 bg-sky-50/50 p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs font-bold text-slate-800">
                      <CheckCircle2 className="h-4 w-4 text-sky-600" />
                      <span>Extracted Packaging Details • Ready for Pharmacist Review</span>
                    </div>
                    <StatusBadge value={ocrJob.schedule_preview.schedule_code} kind="schedule" />
                  </div>

                  {ocrJob.validation_issues.length > 0 && (
                    <div className="flex flex-wrap items-center gap-2 rounded-xl bg-amber-50 p-3 text-xs text-amber-900 ring-1 ring-amber-200">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
                      <span className="font-semibold">Requires Pharmacist Attention:</span>
                      {ocrJob.validation_issues.map((iss) => (
                        <span key={iss} className="rounded-md bg-white px-2 py-0.5 font-mono text-[11px] ring-1 ring-amber-300">
                          {iss}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Field-level cropped visual evidence */}
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {Object.entries(ocrJob.fields)
                      .filter(([k]) => ['medicine_name', 'generic_name', 'manufacturer_name', 'batch_number', 'manufacturing_date', 'expiry_date', 'mrp'].includes(k))
                      .map(([key, f]) => (
                        <div key={key} className="rounded-xl border border-slate-200 bg-white p-3">
                          <div className="flex items-center justify-between">
                            <span className="text-[11px] font-bold uppercase text-slate-500">
                              {key.replace('_', ' ')}
                            </span>
                            <StatusBadge value={f.status} />
                          </div>
                          <p className="mt-1 font-mono text-xs font-semibold text-slate-900">
                            {f.raw_text ?? 'Unreadable / Not found'}
                          </p>
                          <p className="text-[11px] text-slate-500">
                            Confidence: {(f.confidence * 100).toFixed(1)}%
                          </p>
                          {f.crop_data_url && (
                            <img
                              src={f.crop_data_url}
                              alt={`Cropped OCR evidence for ${key}`}
                              className="mt-2 max-h-12 rounded border border-slate-200 object-contain"
                            />
                          )}
                        </div>
                      ))}
                  </div>
                </div>
              )}

              {/* Step 3: Pharmacist Confirmation Form */}
              <form onSubmit={handleConfirmBatch} className="space-y-4">
                <p className="text-sm font-bold text-slate-900">
                  2. Pharmacist Verification & Batch Commit
                </p>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">Brand / Medicine Name *</label>
                    <input
                      required
                      value={brandName}
                      onChange={(e) => setBrandName(e.target.value)}
                      placeholder="e.g., Swimol-650"
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">Generic / Composition</label>
                    <input
                      value={genericName}
                      onChange={(e) => setGenericName(e.target.value)}
                      placeholder="e.g., Paracetamol"
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">Batch Number *</label>
                    <input
                      required
                      value={batchNumber}
                      onChange={(e) => setBatchNumber(e.target.value)}
                      placeholder="Enter exact printed batch"
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">Manufacturer</label>
                    <input
                      value={manufacturer}
                      onChange={(e) => setManufacturer(e.target.value)}
                      placeholder="e.g., Swisschem Healthcare"
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">MFG Date (e.g. FEB/2022)</label>
                    <input
                      value={mfgRaw}
                      onChange={(e) => setMfgRaw(e.target.value)}
                      placeholder="MM/YYYY or MON/YYYY"
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">Expiry Date * (e.g. JAN/2028)</label>
                    <input
                      required
                      value={expRaw}
                      onChange={(e) => setExpRaw(e.target.value)}
                      placeholder="MM/YYYY or MON/YYYY"
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-2 sm:col-span-2">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700">MRP (₹) *</label>
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        required
                        value={mrp}
                        onChange={(e) => setMrp(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700">Pack Size</label>
                      <input
                        value={packSize}
                        onChange={(e) => setPackSize(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700">Received Qty *</label>
                      <input
                        type="number"
                        min="1"
                        required
                        value={quantity}
                        onChange={(e) => setQuantity(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                  </div>
                </div>

                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={quarantineIfExpired}
                    onChange={(e) => setQuarantineIfExpired(e.target.checked)}
                    className="rounded border-slate-300"
                  />
                  If expiry date is in the past, log this batch directly into <strong>Quarantine</strong> (never saleable stock).
                </label>

                <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                  <button
                    type="button"
                    onClick={closeModal}
                    className="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={saving}
                    className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-5 py-2.5 text-sm font-bold text-white hover:bg-sky-700 disabled:opacity-60"
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    {saving ? 'Committing...' : 'Confirm & Save Batch'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
