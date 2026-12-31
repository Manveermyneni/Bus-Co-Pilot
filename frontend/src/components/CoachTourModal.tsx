import { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';
import type { UserRole } from '../context/RoleContext';

const TOUR_STEPS: Record<UserRole | 'default', { title: string; body: string }[]> = {
  driver: [
    {
      title: 'Step 1: Stop safely first',
      body: 'Only use this app when the bus is safely stopped off the road.',
    },
    {
      title: 'Step 2: Pick what happened',
      body: 'Tap the big picture button for Flat tyre, Engine trouble, Noise/smell, Accident, or Something else.',
    },
    {
      title: 'Step 3: Send to depot',
      body: 'If it is a tyre, tap the tyre on the bus picture, share your location, check, and press Send.',
    },
  ],
  mechanic: [
    {
      title: 'Step 1: Check urgent buses',
      body: 'Open "Buses to Check Today" to see buses marked "Needs attention today" at the top.',
    },
    {
      title: 'Step 2: Open a bus',
      body: 'Read the big Health Card, look at the bus picture, and check the top 3 green/red meters.',
    },
    {
      title: 'Step 3: Record your decision',
      body: 'Scroll to "What did you decide?", tap a big button, and save your inspection result.',
    },
  ],
  manager: [
    {
      title: 'Step 1: Review fleet summary',
      body: 'Check how many buses need attention today and download the CSV spreadsheet if needed.',
    },
    {
      title: 'Step 2: Open Incidents',
      body: 'See live incident pins on the map and review suggested spare backup buses (ETA is approximate).',
    },
    {
      title: 'Step 3: Dispatch with your code',
      body: 'Pick a spare bus, enter your role and pseudonymous staff code, and press Dispatch backup.',
    },
  ],
  route_planner: [
    {
      title: 'Step 1: Open Routes',
      body: 'Go to Routes to inspect bus stops, road coverage, and open route suggestions.',
    },
    {
      title: 'Step 2: Review suggestions & calculator',
      body: 'Click any suggestion to inspect buses needed, healthy reserve buses, and daily diesel estimates.',
    },
    {
      title: 'Step 3: Check Governance',
      body: 'Open Reports -> Governance to review data disclosures and human-in-the-loop rules.',
    },
  ],
  default: [
    {
      title: 'Pick your role',
      body: 'Choose Driver, Mechanic, Manager, or Route Planner to see only the screens you need.',
    },
    {
      title: 'Accessibility & language',
      body: 'Use the top bar anytime to switch English / Telugu, change text size, or switch contrast mode.',
    },
  ],
};

export function CoachTourModal({
  open,
  role,
  onClose,
}: {
  open: boolean;
  role: UserRole | null;
  onClose: () => void;
}) {
  const [idx, setIdx] = useState(0);
  const dialogRef = useRef<HTMLDivElement>(null);
  const steps = TOUR_STEPS[role ?? 'default'];

  useEffect(() => {
    if (!open) return;
    setIdx(0);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;
  const step = steps[idx] ?? steps[0];
  const isLast = idx >= steps.length - 1;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 no-print"
      role="dialog"
      aria-modal="true"
      aria-labelledby="coach-tour-title"
    >
      <div
        ref={dialogRef}
        className="bg-bg dark:bg-slate-900 text-body dark:text-slate-100 rounded-2xl border-2 border-primary max-w-md w-full p-6 shadow-2xl space-y-4"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-xs font-bold uppercase text-primary dark:text-indigo-300">
              Quick Guide ({idx + 1} of {steps.length})
            </p>
            <h2 id="coach-tour-title" className="text-lg font-bold mt-0.5">
              {step.title}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Skip guide"
            className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className="text-base leading-relaxed text-slate-700 dark:text-slate-300">{step.body}</p>

        <div className="flex items-center justify-between gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="min-h-[44px] px-3 py-2 text-sm font-semibold text-slate-600 dark:text-slate-400 hover:underline"
          >
            Skip
          </button>
          <button
            type="button"
            onClick={() => (isLast ? onClose() : setIdx((prev) => prev + 1))}
            className="min-h-[48px] px-5 py-2 rounded-xl bg-primary text-white text-sm font-bold hover:opacity-90"
          >
            {isLast ? 'Done' : 'Next'}
          </button>
        </div>
      </div>
    </div>
  );
}
