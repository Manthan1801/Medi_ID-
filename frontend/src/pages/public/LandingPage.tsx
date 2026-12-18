import React from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Camera,
  CheckCircle2,
  FileCheck2,
  Lock,
  QrCode,
  ShieldCheck,
  Sparkles,
  Stethoscope,
} from 'lucide-react';

export const LandingPage: React.FC = () => {
  return (
    <div className="min-h-screen bg-white text-slate-900">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-sky-600 to-teal-600 text-lg font-extrabold text-white shadow-sm">
              +
            </span>
            <div>
              <span className="block text-base font-extrabold tracking-tight text-slate-900">
                MEDI-ID
              </span>
              <span className="block text-[11px] font-medium text-slate-500">
                Digital Medicine Identity
              </span>
            </div>
          </Link>

          <nav className="hidden items-center gap-8 text-sm font-medium text-slate-600 md:flex">
            <a href="#how-it-works" className="hover:text-sky-700">How it works</a>
            <a href="#roles" className="hover:text-sky-700">For Pharmacies & Regulators</a>
            <a href="#trust" className="hover:text-sky-700">Security & Privacy</a>
          </nav>

          <div className="flex items-center gap-3">
            <Link
              to="/login"
              className="rounded-lg px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100"
            >
              Sign in
            </Link>
            <Link
              to="/register"
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-sky-700"
            >
              Start pharmacy workspace
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden bg-gradient-to-b from-slate-950 via-slate-900 to-sky-950 py-20 text-white sm:py-28">
        <div className="mx-auto grid max-w-7xl items-center gap-12 px-4 sm:px-6 lg:grid-cols-12 lg:px-8">
          <div className="lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-full bg-sky-500/15 px-3.5 py-1.5 text-xs font-semibold text-sky-300 ring-1 ring-sky-400/30">
              <Sparkles className="h-3.5 w-3.5" />
              AI-Assisted Stock Intake • Exact Batch Traceability • Schedule H1 Ready
            </div>
            <h1 className="mt-6 text-4xl font-extrabold tracking-tight text-white sm:text-5xl lg:text-6xl">
              The strip can be cut.
              <span className="block bg-gradient-to-r from-sky-400 to-teal-300 bg-clip-text text-transparent">
                The medicine identity should not be lost.
              </span>
            </h1>
            <p className="mt-6 max-w-2xl text-lg leading-relaxed text-slate-300">
              MEDI-ID connects pharmacist-verified AI stock intake with exact FEFO batch dispensing and a
              privacy-safe QR code on every pharmacy bill—so patients always retain verified batch,
              expiry, and leaflet information long after the blister strip is cut.
            </p>
            <div className="mt-8 flex flex-wrap gap-4">
              <Link
                to="/login"
                className="inline-flex items-center gap-2 rounded-xl bg-sky-500 px-6 py-3.5 text-sm font-bold text-slate-950 shadow-lg shadow-sky-500/20 hover:bg-sky-400"
              >
                Open Pharmacy Console
                <ArrowRight className="h-4 w-4" />
              </Link>
              <a
                href="#how-it-works"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-800/60 px-6 py-3.5 text-sm font-semibold text-white hover:bg-slate-800"
              >
                Explore the workflow
              </a>
            </div>
            <div className="mt-8 flex flex-wrap items-center gap-6 text-xs text-slate-400">
              <span className="flex items-center gap-1.5"><CheckCircle2 className="h-4 w-4 text-teal-400" /> Human-in-the-loop OCR</span>
              <span className="flex items-center gap-1.5"><CheckCircle2 className="h-4 w-4 text-teal-400" /> Zero patient PII on public QR</span>
              <span className="flex items-center gap-1.5"><CheckCircle2 className="h-4 w-4 text-teal-400" /> Multi-tenant RLS isolation</span>
            </div>
          </div>

          {/* Visual Card Preview */}
          <div className="lg:col-span-5">
            <div className="rounded-2xl border border-slate-700/80 bg-slate-900/90 p-6 shadow-2xl">
              <div className="flex items-center justify-between border-b border-slate-800 pb-4">
                <div className="flex items-center gap-2">
                  <QrCode className="h-5 w-5 text-teal-400" />
                  <span className="text-sm font-bold text-white">Bill-Linked Patient Record</span>
                </div>
                <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-300 ring-1 ring-emerald-500/30">
                  Verified Batch
                </span>
              </div>
              <div className="mt-5 space-y-4">
                <div className="rounded-xl bg-slate-800/80 p-4">
                  <p className="text-xs font-medium uppercase tracking-wider text-slate-400">Medicine Dispensed</p>
                  <p className="mt-1 text-xl font-bold text-white">Swimol-650 <span className="text-sm font-normal text-sky-300">Paracetamol 650 mg</span></p>
                  <div className="mt-3 grid grid-cols-2 gap-3 text-xs">
                    <div className="rounded-lg bg-slate-900/80 p-2.5">
                      <span className="block text-slate-400">Batch Number</span>
                      <span className="font-mono font-semibold text-white">SWM-2601A</span>
                    </div>
                    <div className="rounded-lg bg-slate-900/80 p-2.5">
                      <span className="block text-slate-400">Expiry Date</span>
                      <span className="font-semibold text-teal-300">07/2028</span>
                    </div>
                  </div>
                </div>
                <div className="flex items-start gap-3 rounded-xl border border-sky-500/20 bg-sky-500/10 p-3.5 text-xs text-sky-100">
                  <Lock className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
                  <p>
                    Public QR pages reveal <strong>only</strong> approved medicine & batch traceability facts.
                    Patient name, mobile number, and prescriptions remain strictly private.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section id="how-it-works" className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <p className="text-xs font-bold uppercase tracking-widest text-sky-600">End-to-End Pipeline</p>
          <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-slate-900">
            Four steps from stock intake to post-cut-strip safety
          </h2>
        </div>
        <div className="mt-12 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
          {[
            {
              step: '01',
              icon: Camera,
              title: 'AI Scan & Evidence Review',
              desc: 'Capture carton or strip via webcam/upload. Adaptive GPU/CPU OCR extracts batch, MFG, EXP & MRP with cropped evidence. Unclear characters are never guessed.',
            },
            {
              step: '02',
              icon: Stethoscope,
              title: 'Batch Ledger & FEFO',
              desc: 'Multiple batches of the same medicine stay distinct in an append-only movement ledger. Expired stock is quarantined; FEFO suggests earliest eligible lots.',
            },
            {
              step: '03',
              icon: QrCode,
              title: 'Atomic Dispensing & QR',
              desc: 'Billing allocates exact batch quantities atomically, enforces effective-date Schedule H1 prescription rules, and issues a cryptographically opaque QR link.',
            },
            {
              step: '04',
              icon: FileCheck2,
              title: 'Scoped Regulatory Audit',
              desc: 'Authorized inspectors access time-bound, pharmacy-scoped H1 registers and SHA-256 verified compliance snapshots—every read and export is audit-logged.',
            },
          ].map((item) => (
            <div key={item.step} className="rounded-2xl border border-slate-200 bg-slate-50/70 p-6 transition hover:border-sky-300 hover:bg-white hover:shadow-md">
              <div className="flex items-center justify-between">
                <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-sky-100 text-sky-700">
                  <item.icon className="h-5 w-5" />
                </span>
                <span className="font-mono text-xs font-bold text-slate-400">{item.step}</span>
              </div>
              <h3 className="mt-4 text-lg font-bold text-slate-900">{item.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{item.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Role Value Props */}
      <section id="roles" className="border-y border-slate-200 bg-slate-50 py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="grid gap-8 lg:grid-cols-3">
            <div className="rounded-2xl bg-white p-8 shadow-sm ring-1 ring-slate-200">
              <span className="text-xs font-bold uppercase tracking-wider text-teal-600">For Patients</span>
              <h3 className="mt-2 text-xl font-bold text-slate-900">Instant Medicine Clarity</h3>
              <p className="mt-3 text-sm text-slate-600">
                Scan the QR printed on your pharmacy bill from any phone camera—no app download or login required—to check exact batch, expiry date, storage instructions, and warnings.
              </p>
            </div>
            <div className="rounded-2xl bg-white p-8 shadow-sm ring-1 ring-slate-200">
              <span className="text-xs font-bold uppercase tracking-wider text-sky-600">For Pharmacies</span>
              <h3 className="mt-2 text-xl font-bold text-slate-900">Faster Intake & Zero Guesswork</h3>
              <p className="mt-3 text-sm text-slate-600">
                Cut repetitive typing during stock receipt, prevent expired stock from entering saleable inventory, and automate statutory 3-year Schedule H1 recordkeeping.
              </p>
            </div>
            <div className="rounded-2xl bg-white p-8 shadow-sm ring-1 ring-slate-200">
              <span className="text-xs font-bold uppercase tracking-wider text-indigo-600">For Regulators</span>
              <h3 className="mt-2 text-xl font-bold text-slate-900">Auditable, Scoped Oversight</h3>
              <p className="mt-3 text-sm text-slate-600">
                Verify H1 compliance through permission-scoped, expiring grants with tamper-evident SHA-256 report digests and privacy-minimised patient references.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Security & Trust */}
      <section id="trust" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="flex flex-col items-start justify-between gap-6 rounded-2xl bg-slate-900 p-8 text-white sm:flex-row sm:items-center sm:p-10">
          <div className="max-w-2xl">
            <div className="flex items-center gap-2 text-teal-400">
              <ShieldCheck className="h-5 w-5" />
              <span className="text-xs font-bold uppercase tracking-wider">Privacy & Compliance First</span>
            </div>
            <h2 className="mt-2 text-2xl font-bold">Public website does not mean public pharmacy data.</h2>
            <p className="mt-2 text-sm text-slate-300">
              Every pharmacy workspace is isolated by tenant ID and PostgreSQL Row Level Security. Prescriptions and OCR images stay in private storage, and QR tokens are high-entropy, hashed, and revocable.
            </p>
          </div>
          <Link
            to="/login"
            className="shrink-0 rounded-xl bg-white px-5 py-3 text-sm font-bold text-slate-900 hover:bg-slate-100"
          >
            Launch Sandbox Demo
          </Link>
        </div>
      </section>

      <footer className="border-t border-slate-200 py-8 text-center text-xs text-slate-500">
        MEDI-ID Platform • PharmEdge • Smart India Hackathon 2026 (SIH26199)
      </footer>
    </div>
  );
};
