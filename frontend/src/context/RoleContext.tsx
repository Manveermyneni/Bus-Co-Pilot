import { createContext, useContext, useState, type ReactNode } from 'react';

/**
 * Prototype role selector stored in React context + localStorage.
 * NOTE: There is NO real login or authentication here.
 * A production deployment must implement proper authentication and RBAC.
 */
export type UserRole = 'driver' | 'mechanic' | 'manager' | 'route_planner';

interface RoleContextValue {
  role: UserRole | null;
  setRole: (role: UserRole | null) => void;
}

const STORAGE_KEY = 'fleet-user-role';

const RoleContext = createContext<RoleContextValue | null>(null);

export function RoleProvider({ children }: { children: ReactNode }) {
  const [role, setRoleState] = useState<UserRole | null>(() => {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (
      saved === 'driver' ||
      saved === 'mechanic' ||
      saved === 'manager' ||
      saved === 'route_planner'
    ) {
      return saved;
    }
    return null;
  });

  const setRole = (next: UserRole | null) => {
    setRoleState(next);
    if (next) {
      window.localStorage.setItem(STORAGE_KEY, next);
    } else {
      window.localStorage.removeItem(STORAGE_KEY);
    }
  };

  return <RoleContext.Provider value={{ role, setRole }}>{children}</RoleContext.Provider>;
}

export function useRole(): RoleContextValue {
  const ctx = useContext(RoleContext);
  if (!ctx) {
    throw new Error('useRole must be used within RoleProvider');
  }
  return ctx;
}
