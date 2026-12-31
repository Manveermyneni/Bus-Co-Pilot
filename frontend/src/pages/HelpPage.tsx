import { CircleDot, MapPin, Printer, Send, Wrench } from 'lucide-react';
import { Card } from '../components/Card';
import { RiskBadge } from '../components/RiskBadge';
import { useLanguage } from '../context/LanguageContext';
import { ABBREVIATION_GUIDE, PLAIN } from '../i18n/plain';

const ROLE_GUIDES = [
  {
    role: 'Driver',
    steps: [
      'Make sure the bus is safely stopped off the road.',
      'Tap "I am a Driver" on the home screen.',
      'Tap what happened (Flat tyre, Engine trouble, Noise/smell, Accident, or Something else).',
      'If it is a flat tyre, tap the tyre on the bus picture.',
      'Tap "Share my location" (if GPS is blocked, the bus last known position is used automatically).',
      'Check your details and press "Send to depot". Save your reference number.',
    ],
  },
  {
    role: 'Mechanic / Depot Staff',
    steps: [
      'Tap "I am a Mechanic / Depot Staff".',
      'Open "Buses to Check Today" — buses marked "Needs attention today" appear at the top.',
      'Tap a bus row to see its Health Card, bus picture, 14-day strip, and top 3 meters.',
      'Scroll to "What did you decide?", tap a big decision button, set the Inspection result, and save.',
      'Use "Print Job Card" for a one-page workshop sheet.',
    ],
  },
  {
    role: 'Manager',
    steps: [
      'Tap "I am a Manager" to review the daily Summary.',
      'Open "Incidents" to view live reported incidents on the map.',
      'Tap an incident to see up to 3 spare backup buses (distance & ETA are approximate).',
      'Enter your role and pseudonymous staff code, then press "Dispatch backup".',
    ],
  },
];

export function HelpPage() {
  const { lang } = useLanguage();
  const p = PLAIN[lang];

  return (
    <>
      <div className="max-w-3xl mx-auto space-y-6 text-lg leading-relaxed no-print">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">{p.helpTitle}</h1>
            <p className="text-base text-slate-600 dark:text-slate-400">{p.helpSubtitle}</p>
          </div>
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-2 min-h-[48px] px-4 rounded-xl bg-primary text-white text-sm font-bold hover:opacity-90"
          >
            <Printer className="w-4 h-4" aria-hidden="true" />
            Print Driver Quick Card
          </button>
        </div>

        {/* Click-by-click guides per role */}
        <div className="space-y-4">
          {ROLE_GUIDES.map((g) => (
            <Card key={g.role} className="p-5 space-y-3">
              <h2 className="text-lg font-bold text-primary dark:text-indigo-300">
                {g.role} — Step-by-Step Guide
              </h2>
              <ol className="list-decimal list-inside space-y-2 text-base text-slate-800 dark:text-slate-200">
                {g.steps.map((s, idx) => (
                  <li key={idx}>{s}</li>
                ))}
              </ol>
            </Card>
          ))}
        </div>

        <Card className="p-5 space-y-4">
          <h2 className="text-lg font-bold">{p.helpStatusLegendTitle}</h2>
          <div className="space-y-3 text-base">
            <div className="flex flex-wrap items-center gap-3">
              <RiskBadge band="High" />
              <span>Check this bus today before sending it on route.</span>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <RiskBadge band="Medium" />
              <span>Bus is OK for now, but monitor it during the next scheduled check.</span>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <RiskBadge band="Low" />
              <span>Bus readings match this bus&apos;s usual level.</span>
            </div>
          </div>
        </Card>

        <Card className="p-5 space-y-3">
          <h2 className="text-lg font-bold">{p.helpTyreLegendTitle}</h2>
          <dl className="divide-y divide-slate-200 dark:divide-slate-800 text-base">
            {ABBREVIATION_GUIDE.map((item) => (
              <div key={item.abbr} className="py-2.5 flex flex-col sm:flex-row sm:gap-4">
                <dt className="font-bold text-primary dark:text-indigo-300 sm:w-40 shrink-0">
                  {item.abbr}
                </dt>
                <dd className="text-slate-700 dark:text-slate-300">{item.meaning}</dd>
              </div>
            ))}
          </dl>
        </Card>
      </div>

      {/* Printable One-Page A4 Driver Quick Card */}
      <section className="print-job-card" aria-hidden="true">
        <div style={{ borderBottom: '3px solid #1D0A69', paddingBottom: '8px', marginBottom: '16px' }}>
          <h1 style={{ fontSize: '22pt', fontWeight: 700, margin: 0, color: '#1D0A69' }}>
            Driver Quick Card — 4 Easy Steps
          </h1>
          <p style={{ fontSize: '12pt', fontWeight: 700, color: '#B91C1C', margin: '6px 0 0' }}>
            SAFETY FIRST: Use this only when the bus is safely stopped.
          </p>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginTop: '20px' }}>
          <div style={{ border: '2px solid #1D0A69', borderRadius: '12px', padding: '16px' }}>
            <Wrench size={36} />
            <h2 style={{ fontSize: '16pt', fontWeight: 700, margin: '8px 0 4px' }}>1. What happened?</h2>
            <p style={{ fontSize: '12pt' }}>Pick your bus number and tap the big picture button for the problem.</p>
          </div>
          <div style={{ border: '2px solid #1D0A69', borderRadius: '12px', padding: '16px' }}>
            <CircleDot size={36} />
            <h2 style={{ fontSize: '16pt', fontWeight: 700, margin: '8px 0 4px' }}>2. Tap the tyre</h2>
            <p style={{ fontSize: '12pt' }}>If it is a flat tyre, tap the tyre on the bus picture (FL, FR, RLO, RLI, RRI, RRO).</p>
          </div>
          <div style={{ border: '2px solid #1D0A69', borderRadius: '12px', padding: '16px' }}>
            <MapPin size={36} />
            <h2 style={{ fontSize: '16pt', fontWeight: 700, margin: '8px 0 4px' }}>3. Share location</h2>
            <p style={{ fontSize: '12pt' }}>Tap "Share my location". If blocked, the last bus GPS ping is used automatically.</p>
          </div>
          <div style={{ border: '2px solid #1D0A69', borderRadius: '12px', padding: '16px' }}>
            <Send size={36} />
            <h2 style={{ fontSize: '16pt', fontWeight: 700, margin: '8px 0 4px' }}>4. Check and Send</h2>
            <p style={{ fontSize: '12pt' }}>Press "Send to depot" and note your reference number. Wait safely for depot guidance.</p>
          </div>
        </div>
      </section>
    </>
  );
}
