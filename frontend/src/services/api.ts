const API_BASE = '/api/v1';

export interface AuthSession {
  access_token: string;
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  organization_id: string | null;
  organization_name: string | null;
  memberships: Array<{
    organization_id: string;
    organization_name: string;
    licence_number: string;
    role: string;
    is_sandbox: boolean;
  }>;
}

export interface OcrField {
  raw_text: string | null;
  value: string | number | null;
  confidence: number;
  source: string;
  status: 'candidate' | 'unresolved' | 'verified';
  bounding_box: number[][] | null;
  crop_data_url: string | null;
}

export interface OcrJobResponse {
  job_id: string;
  status: string;
  device_used: string;
  model: { name: string; version: string; device: string };
  quality: {
    passed: boolean;
    width?: number;
    height?: number;
    blur_score?: number;
    issues: string[];
    guidance?: string | null;
  };
  barcodes: Array<{ symbology: string; payload: string; decoder: string }>;
  fields: Record<string, OcrField>;
  schedule_preview: {
    schedule_code: string;
    verified: boolean;
    requires_h1_register: boolean;
    legal_citation: string | null;
    message: string;
  };
  validation_issues: string[];
  requires_pharmacist_confirmation: boolean;
  can_commit: boolean;
  processing_ms: number | null;
}

export interface BatchItem {
  id: string;
  medicine_id: string;
  brand_name: string;
  generic_name: string | null;
  composition: string | null;
  manufacturer_name: string;
  batch_number: string;
  mfg_raw: string;
  mfg_date: string | null;
  exp_raw: string;
  exp_date: string;
  mrp: number;
  pack_size: string;
  schedule_code: string;
  status: string;
  on_hand_qty: number;
  is_expired: boolean;
  is_near_expiry: boolean;
  ocr_job_id: string | null;
  created_at: string;
}

export interface PublicMediIdData {
  medi_id_code: string;
  status: string;
  dispensed_at: string;
  pharmacy_name: string;
  pharmacy_city: string;
  pharmacy_phone: string | null;
  medicines: Array<{
    brand_name: string;
    generic_name: string | null;
    composition: string | null;
    dosage_form: string | null;
    manufacturer_name: string;
    batch_number: string;
    mfg_raw: string;
    exp_raw: string;
    exp_date: string;
    pack_size: string;
    quantity_dispensed: number;
    schedule_code: string;
    verification_status: string;
    pack_image_url: string | null;
    leaflet_summary: string | null;
    storage_instructions: string | null;
    warnings: string | null;
    prescription_required_notice: string | null;
    side_effects_advisory: string | null;
  }>;
  traceability_notice: string;
}

function getStoredToken(): string | null {
  try {
    const raw = localStorage.getItem('medi_id_session');
    if (!raw) return null;
    return (JSON.parse(raw) as AuthSession).access_token;
  } catch {
    return null;
  }
}

async function request<T>(path: string, init: RequestInit = {}, auth = true): Promise<T> {
  const headers = new Headers(init.headers || {});
  if (auth) {
    const token = getStoredToken();
    if (token) headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg =
      data?.detail?.error?.message ||
      data?.detail?.message ||
      (typeof data?.detail === 'string' ? data.detail : null) ||
      `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data as T;
}

export const api = {
  health: async () => {
    const res = await fetch('/health');
    return res.json();
  },

  login: (email: string, password: string) =>
    request<AuthSession>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }, false),

  registerPharmacy: (payload: Record<string, string>) =>
    request<AuthSession>('/auth/register-pharmacy', {
      method: 'POST',
      body: JSON.stringify(payload),
    }, false),

  dashboardSummary: () => request<any>('/dashboard/summary'),

  listInventory: (params?: { q?: string; schedule?: string; batch_status?: string }) => {
    const sp = new URLSearchParams();
    if (params?.q) sp.set('q', params.q);
    if (params?.schedule && params.schedule !== 'ALL') sp.set('schedule', params.schedule);
    if (params?.batch_status && params.batch_status !== 'ALL') sp.set('batch_status', params.batch_status);
    const qs = sp.toString();
    return request<BatchItem[]>(`/inventory${qs ? `?${qs}` : ''}`);
  },

  createManualBatch: (payload: Record<string, any>) =>
    request<BatchItem>('/batches', { method: 'POST', body: JSON.stringify(payload) }),

  quarantineBatch: (batchId: string, reason: string) =>
    request<BatchItem>(`/batches/${batchId}/quarantine?reason=${encodeURIComponent(reason)}`, {
      method: 'POST',
    }),

  getFefoSuggestion: (medicineId: string, qty: number) =>
    request<any>(`/inventory/fefo/${medicineId}?qty=${qty}`),

  scanMedicinePack: (file: File, signal?: AbortSignal) => {
    const fd = new FormData();
    fd.append('file', file);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 35000);
    if (signal) {
      signal.addEventListener('abort', () => controller.abort(), { once: true });
    }
    return request<OcrJobResponse>('/stock/scan', {
      method: 'POST',
      body: fd,
      signal: controller.signal,
    }).finally(() => clearTimeout(timer));
  },

  confirmOcrBatch: (jobId: string, payload: Record<string, any>) =>
    request<BatchItem>(`/stock/scan/${jobId}/confirm`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  uploadPrescription: (formData: FormData) =>
    request<any>('/prescriptions/upload', { method: 'POST', body: formData }),

  verifyPrescription: (prescriptionId: string, decision: 'verified' | 'rejected', notes = '') => {
    const fd = new FormData();
    fd.append('decision', decision);
    fd.append('notes', notes);
    return request<any>(`/prescriptions/${prescriptionId}/verify`, { method: 'POST', body: fd });
  },

  createDispensing: (payload: Record<string, any>) =>
    request<any>('/dispensing', { method: 'POST', body: JSON.stringify(payload) }),

  listMediIdRecords: () => request<any[]>('/medi-id'),

  lookupPublicMediId: (token: string) =>
    request<PublicMediIdData>(`/medi-id/${encodeURIComponent(token)}`, {}, false),

  revokeMediId: (recordId: string, reason: string) =>
    request<any>(`/medi-id/${recordId}/revoke`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  listRegulatoryGrants: () => request<any[]>('/regulatory/grants'),

  getH1Register: (params?: { organization_id?: string; status_filter?: string }) => {
    const sp = new URLSearchParams();
    if (params?.organization_id) sp.set('organization_id', params.organization_id);
    if (params?.status_filter && params.status_filter !== 'All') sp.set('status_filter', params.status_filter);
    const qs = sp.toString();
    return request<any[]>(`/regulatory/h1-register${qs ? `?${qs}` : ''}`);
  },

  createReport: (payload: Record<string, any>) =>
    request<any>('/regulatory/reports', { method: 'POST', body: JSON.stringify(payload) }),

  listReports: (organizationId?: string) =>
    request<any[]>(`/regulatory/reports${organizationId ? `?organization_id=${organizationId}` : ''}`),

  listAuditLog: (organizationId?: string) =>
    request<any[]>(`/regulatory/audit-log${organizationId ? `?organization_id=${organizationId}` : ''}`),
};
