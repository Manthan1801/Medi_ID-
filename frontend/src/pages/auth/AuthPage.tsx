import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowRight, Building2, Lock, ShieldCheck, UserCheck } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';

interface AuthPageProps {
  mode: 'login' | 'register';
}

const SANDBOX_ACCOUNTS = [
  { label: 'Pharmacist (ABC Pharmacy)', email: 'pharmacist@abcpharmacy.in', role: 'Pharmacist' },
  { label: 'Pharmacy Owner (ABC Pharmacy)', email: 'owner@abcpharmacy.in', role: 'Owner' },
  { label: 'Inspector (Maharashtra FDA)', email: 'regulator@cdsco-demo.gov.in', role: 'Regulator' },
  { label: 'Tenant B Pharmacist (Isolation Test)', email: 'pharmacist@apexmedico.in', role: 'Tenant B' },
];

export const AuthPage: React.FC<AuthPageProps> = ({ mode }) => {
  const { login, registerPharmacy } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState('pharmacist@abcpharmacy.in');
  const [password, setPassword] = useState('MediId@2026');
  const [pharmacyName, setPharmacyName] = useState('');
  const [licenceNumber, setLicenceNumber] = useState('');
  const [address, setAddress] = useState('');
  const [city, setCity] = useState('Pune');
  const [state, setState] = useState('Maharashtra');
  const [ownerName, setOwnerName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const redirectAfterAuth = (role: string) => {
    if (role === 'regulator') {
      navigate('/regulator');
    } else {
      navigate('/app/dashboard');
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === 'login') {
        const sess = await login(email, password);
        redirectAfterAuth(sess.role);
      } else {
        const sess = await registerPharmacy({
          pharmacy_name: pharmacyName,
          licence_number: licenceNumber,
          address,
          city,
          state,
          owner_name: ownerName,
          owner_email: email,
          password,
        });
        redirectAfterAuth(sess.role);
      }
    } catch (err: any) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  const quickLogin = async (sandboxEmail: string) => {
    setError(null);
    setLoading(true);
    try {
      const sess = await login(sandboxEmail, 'MediId@2026');
      redirectAfterAuth(sess.role);
    } catch (err: any) {
      setError(err.message || 'Login failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col justify-center bg-slate-50 px-4 py-12 sm:px-6 lg:px-8">
      <div className="mx-auto w-full max-w-md">
        <Link to="/" className="flex items-center justify-center gap-2.5">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-sky-600 to-teal-600 text-lg font-extrabold text-white">
            +
          </span>
          <span className="text-xl font-extrabold tracking-tight text-slate-900">MEDI-ID</span>
        </Link>

        <h1 className="mt-6 text-center text-2xl font-extrabold text-slate-900">
          {mode === 'login' ? 'Sign in to your workspace' : 'Register your pharmacy workspace'}
        </h1>
        <p className="mt-2 text-center text-sm text-slate-600">
          {mode === 'login' ? (
            <>
              New pharmacy?{' '}
              <Link to="/register" className="font-semibold text-sky-600 hover:text-sky-700">
                Create a tenant workspace
              </Link>
            </>
          ) : (
            <>
              Already have an account?{' '}
              <Link to="/login" className="font-semibold text-sky-600 hover:text-sky-700">
                Sign in
              </Link>
            </>
          )}
        </p>

        <div className="mt-8 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
          {error && (
            <div className="mb-4 flex items-center gap-2 rounded-xl bg-rose-50 p-3 text-xs font-medium text-rose-700 ring-1 ring-rose-200" role="alert">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">Pharmacy Name</label>
                  <input
                    required
                    value={pharmacyName}
                    onChange={(e) => setPharmacyName(e.target.value)}
                    placeholder="e.g., Wellness Care Pharmacy"
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">Drug Licence No.</label>
                    <input
                      required
                      value={licenceNumber}
                      onChange={(e) => setLicenceNumber(e.target.value)}
                      placeholder="MH-PH-51204"
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">Owner Full Name</label>
                    <input
                      required
                      value={ownerName}
                      onChange={(e) => setOwnerName(e.target.value)}
                      placeholder="Dr. Anita Deshmukh"
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">Pharmacy Address</label>
                  <input
                    required
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    placeholder="Street & locality"
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">City</label>
                    <input
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">State</label>
                    <input
                      value={state}
                      onChange={(e) => setState(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                    />
                  </div>
                </div>
              </>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700">Work Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700">Password</label>
              <input
                type="password"
                required
                minLength={mode === 'register' ? 8 : 6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-sky-600 px-4 py-3 text-sm font-bold text-white shadow-sm hover:bg-sky-700 disabled:opacity-60"
            >
              {loading ? 'Authenticating...' : mode === 'login' ? 'Sign in' : 'Create Pharmacy Workspace'}
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>

          {mode === 'login' && (
            <div className="mt-6 border-t border-slate-200 pt-5">
              <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-500">
                <UserCheck className="h-3.5 w-3.5 text-sky-600" />
                Sandbox Quick Sign-In (Synthetic Dev Data)
              </div>
              <div className="mt-3 grid gap-2">
                {SANDBOX_ACCOUNTS.map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    disabled={loading}
                    onClick={() => quickLogin(acc.email)}
                    className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-left text-xs transition hover:border-sky-300 hover:bg-sky-50"
                  >
                    <span className="font-semibold text-slate-800">{acc.label}</span>
                    <span className="rounded-md bg-white px-2 py-0.5 text-[11px] font-medium text-slate-600 ring-1 ring-slate-200">
                      {acc.role}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        <p className="mt-4 flex items-center justify-center gap-1.5 text-xs text-slate-500">
          <Lock className="h-3.5 w-3.5" /> Multi-tenant JWT + PostgreSQL RLS ready
        </p>
      </div>
    </div>
  );
};
