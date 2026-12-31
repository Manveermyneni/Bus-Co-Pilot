import { createContext, useContext, useState, type ReactNode } from 'react';
import { useDays } from '../api';

interface DayContextValue {
  selectedDay: number | undefined;
  setSelectedDay: (day: number) => void;
  availableDays: number[];
  isLoading: boolean;
}

const DayContext = createContext<DayContextValue | null>(null);

export function DayProvider({ children }: { children: ReactNode }) {
  const daysQuery = useDays();
  const [overrideDay, setOverrideDay] = useState<number | undefined>(undefined);

  const availableDays = daysQuery.data?.days ?? [];
  const selectedDay = overrideDay ?? daysQuery.data?.max_day ?? undefined;

  return (
    <DayContext.Provider
      value={{
        selectedDay,
        setSelectedDay: setOverrideDay,
        availableDays,
        isLoading: daysQuery.isLoading,
      }}
    >
      {children}
    </DayContext.Provider>
  );
}

export function useSelectedDay(): DayContextValue {
  const ctx = useContext(DayContext);
  if (!ctx) {
    throw new Error('useSelectedDay must be used within DayProvider');
  }
  return ctx;
}
