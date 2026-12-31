import { Briefcase, Bus, MapPin, Shield, Wrench } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { useLanguage } from '../context/LanguageContext';
import { useRole, type UserRole } from '../context/RoleContext';
import { PLAIN_EN, PLAIN_TE } from '../i18n/plain';

const ROLE_CARDS: {
  role: UserRole;
  en: string;
  te: string;
  dest: string;
  Icon: typeof Bus;
  desc: string;
}[] = [
  {
    role: 'driver',
    en: PLAIN_EN.roleDriver,
    te: PLAIN_TE.roleDriver, // needs native-speaker review
    dest: '/report',
    Icon: Bus,
    desc: 'Report a puncture, engine issue, or roadside problem in a few taps.',
  },
  {
    role: 'mechanic',
    en: PLAIN_EN.roleMechanic,
    te: PLAIN_TE.roleMechanic, // needs native-speaker review
    dest: '/overview',
    Icon: Wrench,
    desc: 'See buses to check today, open job cards, and inspect tyres.',
  },
  {
    role: 'manager',
    en: PLAIN_EN.roleManager,
    te: PLAIN_TE.roleManager, // needs native-speaker review
    dest: '/today',
    Icon: Briefcase,
    desc: 'View fleet summary, incidents, routes, and approve backup bus dispatch.',
  },
  {
    role: 'route_planner',
    en: 'I am a Route Planner',
    te: 'నేను రూట్ ప్లానర్‌ని', // needs native-speaker review
    dest: '/routes',
    Icon: MapPin,
    desc: 'Review route coverage, stop suggestions, and network change decisions.',
  },
];

export function RoleChooserPage() {
  const navigate = useNavigate();
  const { setRole } = useRole();
  const { lang } = useLanguage();

  const pickRole = (role: UserRole, dest: string) => {
    setRole(role);
    navigate(dest);
  };

  return (
    <div className="max-w-3xl mx-auto py-6 sm:py-10 space-y-6">
      <div className="text-center space-y-2">
        <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-primary dark:text-slate-100">
          {PLAIN_EN.chooseRoleTitle} / {PLAIN_TE.chooseRoleTitle}
        </h1>
        <p className="text-base text-slate-600 dark:text-slate-400">
          {lang === 'te' ? PLAIN_TE.chooseRoleSubtitle : PLAIN_EN.chooseRoleSubtitle}
        </p>
      </div>

      <div className="space-y-4">
        {ROLE_CARDS.map(({ role, en, te, dest, Icon, desc }) => (
          <button
            key={role}
            type="button"
            onClick={() => pickRole(role, dest)}
            className="w-full min-h-[84px] text-left rounded-2xl border-2 border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-900 hover:border-primary hover:bg-primary-tint/60 dark:hover:bg-slate-800 p-5 flex items-center gap-4 transition-colors shadow-xs"
          >
            <div className="w-14 h-14 rounded-xl bg-primary text-white flex items-center justify-center shrink-0">
              <Icon className="w-7 h-7" aria-hidden="true" />
            </div>
            <div className="space-y-0.5 min-w-0">
              <div className="text-lg font-bold text-primary dark:text-slate-100">
                {en}
              </div>
              <div className="text-base font-medium text-slate-700 dark:text-slate-300">
                {te}
              </div>
              <p className="text-sm text-slate-600 dark:text-slate-400">{desc}</p>
            </div>
          </button>
        ))}
      </div>

      <div className="text-center pt-2">
        <Link
          to="/model"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary dark:text-indigo-300 underline underline-offset-2"
        >
          <Shield className="w-3.5 h-3.5" aria-hidden="true" />
          {PLAIN_EN.technicalTeam} (Model Performance &amp; Governance)
        </Link>
      </div>
    </div>
  );
}
