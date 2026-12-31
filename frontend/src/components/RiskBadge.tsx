import { AlertTriangle, CheckCircle2, ShieldAlert } from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { PLAIN } from '../i18n/plain';
import type { RiskBand } from '../types';

/** Each status uses a distinct icon, plain-language text label, AND border weight/style. */
const BAND_STYLE: Record<
  RiskBand,
  { classes: string; Icon: typeof CheckCircle2 }
> = {
  Low: {
    classes:
      'bg-emerald-50 text-risk-low border border-solid border-risk-low dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-400',
    Icon: CheckCircle2,
  },
  Medium: {
    classes:
      'bg-amber-50 text-risk-medium border-2 border-dashed border-risk-medium dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-400',
    Icon: AlertTriangle,
  },
  High: {
    classes:
      'bg-red-50 text-risk-high border-2 border-solid border-risk-high font-bold dark:bg-red-500/20 dark:text-red-200 dark:border-red-400',
    Icon: ShieldAlert,
  },
};

export function RiskBadge({ band }: { band: RiskBand }) {
  const { lang } = useLanguage();
  const p = PLAIN[lang];
  const { classes, Icon } = BAND_STYLE[band];
  const label =
    band === 'High' ? p.riskHigh : band === 'Medium' ? p.riskMedium : p.riskLow;

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold whitespace-nowrap ${classes}`}
    >
      <Icon className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
