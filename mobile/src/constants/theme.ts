/** Color, surface and layout tokens shared across the bilingual mobile client. */
export type Palette = {
  statement: string;
  statementText: string;
  statementMuted: string;
  statementAccent: string;
  highlight: string;
  coolSurface: string;
  accent: string;
  accentInk: string;
  accentSoft: string;
  paper: string;
  surface: string;
  ink: string;
  muted: string;
  line: string;
  lineSoft: string;
  red: string;
  redSoft: string;
  redBorder: string;
  redInk: string;
  amber: string;
  amberSoft: string;
  green: string;
  greenSoft: string;
  greenBorder: string;
  neutralBg: string;
  neutralText: string;
  nav: string;
  topbar: string;
  navInactive: string;
  scrim: string;
  onAccent: string;
  disabled: string;
  tipBg: string;
  tipBorder: string;
  tipIcon: string;
  smsOut: string;
  reserve: string;
  trackBg: string;
  heroFrom: string;
  heroTo: string;
  signInFrom: string;
  brandFill: string;
  inputBorder: string;
  tabsBg: string;
};

export const light: Palette = {
  statement: '#b9460b',
  statementText: '#fffaf5',
  statementMuted: '#fff7ee',
  statementAccent: '#fff3e6',
  highlight: '#f57b38',
  coolSurface: '#fff6ed',
  accent: '#b5450c',
  accentInk: '#913506',
  accentSoft: '#fff0e5',
  paper: '#fffcf8',
  surface: '#ffffff',
  ink: '#232323',
  muted: '#5d5b57',
  line: '#e4dfd9',
  lineSoft: '#eee8e2',
  red: '#a82720',
  redSoft: '#fcebe8',
  redBorder: '#f2ccc7',
  redInk: '#a82720',
  amber: '#9a5b05',
  amberSoft: '#fff4d6',
  green: '#16704e',
  greenSoft: '#e8f5ed',
  greenBorder: '#acd5c1',
  neutralBg: '#f1efec',
  neutralText: '#514d48',
  nav: '#fffdfb',
  topbar: '#fff8f1',
  navInactive: '#524d47',
  scrim: 'rgba(28,24,20,0.52)',
  onAccent: '#ffffff',
  disabled: '#e2dcd6',
  tipBg: '#fff2e4',
  tipBorder: '#f0dac3',
  tipIcon: '#ffdab2',
  smsOut: '#fff0e5',
  reserve: '#896018',
  trackBg: '#e7e2dd',
  heroFrom: '#ae340f',
  heroTo: '#703420',
  signInFrom: '#fff1e6',
  brandFill: '#b5450c',
  inputBorder: '#95897f',
  tabsBg: '#f1eeea',
};

export const dark: Palette = {
  statement: '#89360e',
  statementText: '#fffaf5',
  statementMuted: '#fff7ee',
  statementAccent: '#fff3e6',
  highlight: '#ff924f',
  coolSurface: '#252b2e',
  accent: '#ff9b5c',
  accentInk: '#ffb989',
  accentSoft: '#452c20',
  paper: '#191817',
  surface: '#232220',
  ink: '#fbf5ef',
  muted: '#c2b8ad',
  line: '#48423d',
  lineSoft: '#393531',
  red: '#ef7a70',
  redSoft: '#3b1f1d',
  redBorder: '#5e312d',
  redInk: '#f4a79f',
  amber: '#e5b155',
  amberSoft: '#3a2e12',
  green: '#6fcf9f',
  greenSoft: '#143527',
  greenBorder: '#376952',
  neutralBg: '#383430',
  neutralText: '#e6dcd1',
  nav: '#292724',
  topbar: '#211f1d',
  navInactive: '#cbc3ba',
  scrim: 'rgba(15,13,11,0.75)',
  onAccent: '#31190b',
  disabled: '#393531',
  tipBg: '#392d20',
  tipBorder: '#584532',
  tipIcon: '#604423',
  smsOut: '#472e21',
  reserve: '#e5b155',
  trackBg: '#453e38',
  heroFrom: '#8e370f',
  heroTo: '#653020',
  signInFrom: '#33271e',
  brandFill: '#a44110',
  inputBorder: '#948376',
  tabsBg: '#383430',
};

export const palettes = { light, dark } as const;

export const radius = { field: 15, card: 18, cardLg: 24, pill: 24, button: 16, sheet: 26, chip: 20 } as const;

export const fonts = {
  text: 'HindSiliguri_400Regular',
  textMedium: 'HindSiliguri_500Medium',
  textSemi: 'HindSiliguri_600SemiBold',
  textBold: 'HindSiliguri_700Bold',
  fig: 'Inter_500Medium',
  figSemi: 'Inter_600SemiBold',
  figBold: 'Inter_700Bold',
  figXBold: 'Inter_800ExtraBold',
} as const;

export const layout = { topbar: 64, bottomNav: 76, fabBottom: 24, gutter: 16, scrollBottom: 110, readingWidth: 760 } as const;

export const shadow = {
  segment: { boxShadow: '0 2px 7px rgba(22,50,46,0.09)' },
  chart: { boxShadow: '0 8px 24px rgba(23,51,47,0.08)' },
  message: { boxShadow: '0 3px 10px rgba(20,80,66,0.08)' },
  signInLogo: { boxShadow: '0 8px 24px rgba(108,54,22,0.12)' },
  signInCard: { boxShadow: '0 8px 32px rgba(57,42,30,0.07)' },
  card: { shadowColor: '#382b23', shadowOpacity: 0.06, shadowRadius: 18, shadowOffset: { width: 0, height: 4 }, elevation: 2 },
  hero: { shadowColor: '#302920', shadowOpacity: 0.08, shadowRadius: 24, shadowOffset: { width: 0, height: 8 }, elevation: 3 },
  cash: { shadowColor: '#713818', shadowOpacity: 0.1, shadowRadius: 28, shadowOffset: { width: 0, height: 10 }, elevation: 6 },
  fab: { shadowColor: '#713818', shadowOpacity: 0.12, shadowRadius: 22, shadowOffset: { width: 0, height: 8 }, elevation: 6 },
  button: { shadowColor: '#713818', shadowOpacity: 0.09, shadowRadius: 16, shadowOffset: { width: 0, height: 6 }, elevation: 2 },
} as const;
