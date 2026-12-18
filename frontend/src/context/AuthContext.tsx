import React, { createContext, useContext, useEffect, useState } from 'react';
import { api, AuthSession } from '../services/api';

interface AuthContextValue {
  session: AuthSession | null;
  login: (email: string, password: string) => Promise<AuthSession>;
  registerPharmacy: (payload: Record<string, string>) => Promise<AuthSession>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [session, setSession] = useState<AuthSession | null>(() => {
    try {
      const raw = localStorage.getItem('medi_id_session');
      return raw ? (JSON.parse(raw) as AuthSession) : null;
    } catch {
      return null;
    }
  });

  useEffect(() => {
    if (session) {
      localStorage.setItem('medi_id_session', JSON.stringify(session));
    } else {
      localStorage.removeItem('medi_id_session');
    }
  }, [session]);

  const login = async (email: string, password: string) => {
    const data = await api.login(email, password);
    setSession(data);
    return data;
  };

  const registerPharmacy = async (payload: Record<string, string>) => {
    const data = await api.registerPharmacy(payload);
    setSession(data);
    return data;
  };

  const logout = () => setSession(null);

  return (
    <AuthContext.Provider value={{ session, login, registerPharmacy, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
