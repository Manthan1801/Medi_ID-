import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { LandingPage } from './pages/public/LandingPage';
import { PatientQrPage } from './pages/public/PatientQrPage';
import { AuthPage } from './pages/auth/AuthPage';
import { AppShell } from './components/AppShell';
import { DashboardPage } from './pages/app/DashboardPage';
import { InventoryOcrPage } from './pages/app/InventoryOcrPage';
import { DispensingPage } from './pages/app/DispensingPage';
import { RecordsPage } from './pages/app/RecordsPage';
import { CompliancePage } from './pages/app/CompliancePage';

const RequireAuth: React.FC<{ roles: string[]; children: React.ReactNode }> = ({ roles, children }) => {
  const { session } = useAuth();
  if (!session) return <Navigate to="/login" replace />;
  if (!roles.includes(session.role)) {
    return <Navigate to={session.role === 'regulator' ? '/regulator' : '/app/dashboard'} replace />;
  }
  return <>{children}</>;
};

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          {/* Public Routes */}
          <Route path="/" element={<LandingPage />} />
          <Route path="/m/:token" element={<PatientQrPage />} />
          <Route path="/login" element={<AuthPage mode="login" />} />
          <Route path="/register" element={<AuthPage mode="register" />} />

          {/* Pharmacy Workspace */}
          <Route
            path="/app"
            element={
              <RequireAuth roles={['owner', 'pharmacist']}>
                <AppShell variant="pharmacy" />
              </RequireAuth>
            }
          >
            <Route index element={<Navigate to="dashboard" replace />} />
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="inventory" element={<InventoryOcrPage />} />
            <Route path="dispensing" element={<DispensingPage />} />
            <Route path="records" element={<RecordsPage />} />
            <Route path="compliance" element={<CompliancePage />} />
          </Route>

          {/* Regulator Workspace */}
          <Route
            path="/regulator"
            element={
              <RequireAuth roles={['regulator']}>
                <AppShell variant="regulator" />
              </RequireAuth>
            }
          >
            <Route index element={<CompliancePage />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
