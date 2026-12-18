import React, { useState } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  FileBarChart2,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  QrCode,
  ShieldCheck,
  ShoppingBag,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

interface AppShellProps {
  variant: 'pharmacy' | 'regulator';
}

export const AppShell: React.FC<AppShellProps> = ({ variant }) => {
  const { session, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navItems =
    variant === 'pharmacy'
      ? [
          { to: '/app/dashboard', label: 'Dashboard', icon: LayoutDashboard },
          { to: '/app/inventory', label: 'Inventory & OCR', icon: Package },
          { to: '/app/dispensing', label: 'Dispensing & Billing', icon: ShoppingBag },
          { to: '/app/records', label: 'MEDI-ID QR Records', icon: QrCode },
          { to: '/app/compliance', label: 'Schedule H1 & Reports', icon: FileBarChart2 },
        ]
      : [
          { to: '/regulator', label: 'Scoped H1 Oversight', icon: ShieldCheck },
        ];

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-200 bg-slate-950 text-slate-200 lg:flex no-print">
        <div className="flex items-center gap-2.5 border-b border-slate-800 px-5 py-5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500 to-teal-500 font-extrabold text-slate-950">
            +
          </span>
          <div>
            <span className="block text-sm font-extrabold tracking-tight text-white">MEDI-ID</span>
            <span className="block text-[11px] text-slate-400">
              {variant === 'regulator' ? 'Regulator Portal' : 'Pharmacy Console'}
            </span>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4" aria-label="Main navigation">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/regulator'}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? 'bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/30'
                    : 'text-slate-300 hover:bg-slate-900 hover:text-white'
                }`
              }
            >
              <item.icon className="h-4 w-4" aria-hidden="true" />
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-800 p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="truncate text-xs font-bold text-white">{session?.full_name}</p>
              <p className="truncate text-[11px] text-slate-400">
                {session?.organization_name || session?.role}
              </p>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              title="Sign out"
              className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile Header */}
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 lg:hidden no-print">
          <Link to="/" className="flex items-center gap-2 font-extrabold text-slate-900">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-600 text-white">+</span>
            MEDI-ID
          </Link>
          <button
            type="button"
            onClick={() => setMobileOpen(!mobileOpen)}
            aria-label="Toggle navigation"
            className="rounded-lg border border-slate-200 p-2 text-slate-700"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </header>

        {mobileOpen && (
          <div className="border-b border-slate-200 bg-slate-950 p-3 text-white lg:hidden no-print">
            <nav className="space-y-1">
              {navItems.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={() => setMobileOpen(false)}
                  className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-slate-200 hover:bg-slate-800"
                >
                  <item.icon className="h-4 w-4" />
                  {item.label}
                </NavLink>
              ))}
              <button
                type="button"
                onClick={handleLogout}
                className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-rose-300 hover:bg-slate-800"
              >
                <LogOut className="h-4 w-4" /> Sign out
              </button>
            </nav>
          </div>
        )}

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
