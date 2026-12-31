/**
 * Plain-language English & Telugu dictionary for non-technical users.
 * Every Telugu translation is marked `// needs native-speaker review`.
 */

import type { Lang } from '../lib/i18n';

export const PLAIN_EN = {
  // Roles
  chooseRoleTitle: 'Who are you today?',
  chooseRoleSubtitle: 'Pick your role to see only the screens you need.',
  prototypeNoLoginNote:
    'Prototype only — there is no real login here. A real depot deployment needs proper sign-in and permissions.',
  roleDriver: 'I am a Driver',
  roleMechanic: 'I am a Mechanic / Depot Staff',
  roleManager: 'I am a Manager',
  changeRole: 'Change role',
  technicalTeam: 'Technical team',

  // Navigation
  navHome: 'Home',
  navReport: 'Report a Problem',
  navBusesToCheck: 'Buses to Check Today',
  navIncidents: 'Incidents',
  navJobCards: 'Job Cards',
  navSummary: 'Summary',
  navHelp: 'Help',

  // Plain-language replacements
  breakdownChance: 'Breakdown chance',
  usualLevel: "this bus's usual level",
  whyFlagged: 'Why this bus is flagged',
  busesToCheckToday: 'Buses to check today',
  riskHigh: 'Needs attention today',
  riskMedium: 'Keep an eye on it',
  riskLow: 'Good',
  allBands: 'All',
  pendingVerification: 'Still checking (need 7 more days)',
  exportCsv: 'Download bus list (CSV spreadsheet)',

  // Help
  helpTitle: 'Help & Guide',
  helpSubtitle: 'Simple guide to colours, icons, and short words used in this portal.',
  helpTyreLegendTitle: 'Short tyre & measurement words explained',
  helpStatusLegendTitle: 'What each status icon means',
};

// needs native-speaker review
export const PLAIN_TE: typeof PLAIN_EN = {
  // Roles
  chooseRoleTitle: 'ఈరోజు మీరు ఎవరు?', // needs native-speaker review
  chooseRoleSubtitle: 'మీకు అవసరమైన స్క్రీన్లను మాత్రమే చూడటానికి మీ పాత్రను ఎంచుకోండి.', // needs native-speaker review
  prototypeNoLoginNote:
    'ఇది ప్రోటోటైప్ మాత్రమే — అసలు లాగిన్ లేదు. నిజమైన డిపోలో సరైన లాగిన్ మరియు అనుమతులు అవసరం.', // needs native-speaker review
  roleDriver: 'నేను డ్రైవర్‌ని', // needs native-speaker review
  roleMechanic: 'నేను మెకానిక్ / డిపో సిబ్బందిని', // needs native-speaker review
  roleManager: 'నేను మేనేజర్‌ని', // needs native-speaker review
  changeRole: 'పాత్ర మార్చండి', // needs native-speaker review
  technicalTeam: 'సాంకేతిక బృందం', // needs native-speaker review

  // Navigation
  navHome: 'హోమ్', // needs native-speaker review
  navReport: 'సమస్యను నివేదించండి', // needs native-speaker review
  navBusesToCheck: 'ఈరోజు తనిఖీ చేయాల్సిన బస్సులు', // needs native-speaker review
  navIncidents: 'సంఘటనలు', // needs native-speaker review
  navJobCards: 'జాబ్ కార్డులు', // needs native-speaker review
  navSummary: 'సారాంశం', // needs native-speaker review
  navHelp: 'సహాయం', // needs native-speaker review

  // Plain-language replacements
  breakdownChance: 'చెడిపోయే అవకాశం', // needs native-speaker review
  usualLevel: 'ఈ బస్సు సాధారణ స్థాయి', // needs native-speaker review
  whyFlagged: 'ఈ బస్సు ఎందుకు చూపబడింది', // needs native-speaker review
  busesToCheckToday: 'ఈరోజు తనిఖీ చేయాల్సిన బస్సులు', // needs native-speaker review
  riskHigh: 'ఈరోజు శ్రద్ధ అవసరం', // needs native-speaker review
  riskMedium: 'గమనిస్తూ ఉండండి', // needs native-speaker review
  riskLow: 'బాగుంది', // needs native-speaker review
  allBands: 'అన్నీ', // needs native-speaker review
  pendingVerification: 'ఇంకా నిర్ధారించబడుతోంది (7 రోజులు)', // needs native-speaker review
  exportCsv: 'బస్సుల జాబితా డౌన్‌లోడ్ (CSV)', // needs native-speaker review

  // Help
  helpTitle: 'సహాయం & మార్గదర్శి', // needs native-speaker review
  helpSubtitle: 'ఈ పోర్టల్‌లోని రంగులు, చిహ్నాలు మరియు సంక్షిప్త పదాల సులభ వివరణ.', // needs native-speaker review
  helpTyreLegendTitle: 'టైర్ మరియు కొలత సంక్షిప్త పదాలు', // needs native-speaker review
  helpStatusLegendTitle: 'ప్రతి స్థితి చిహ్నం అర్థం', // needs native-speaker review
};

export const PLAIN: Record<Lang, typeof PLAIN_EN> = {
  en: PLAIN_EN,
  te: PLAIN_TE,
};

export const ABBREVIATION_GUIDE: { abbr: string; meaning: string }[] = [
  { abbr: 'FL', meaning: 'Front Left tyre' },
  { abbr: 'FR', meaning: 'Front Right tyre' },
  { abbr: 'RLO / RL-Outer', meaning: 'Rear Left Outer tyre' },
  { abbr: 'RLI / RL-Inner', meaning: 'Rear Left Inner tyre' },
  { abbr: 'RRI / RR-Inner', meaning: 'Rear Right Inner tyre' },
  { abbr: 'RRO / RR-Outer', meaning: 'Rear Right Outer tyre' },
  { abbr: 'kPa', meaning: 'Kilopascal — unit for air pressure and oil pressure' },
  { abbr: '°C', meaning: 'Degrees Celsius — engine coolant temperature' },
  { abbr: 'V', meaning: 'Volts — battery electrical charge' },
  { abbr: 'GPS', meaning: 'Global Positioning System — bus location ping' },
  { abbr: 'CSV', meaning: 'Spreadsheet file that opens in Excel or Google Sheets' },
];
