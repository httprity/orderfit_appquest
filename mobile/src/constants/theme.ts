/**
 * Design tokens ported 1:1 from the Figma Make prototype (index.css :root).
 * The dark scheme is derived from the same hues: deep teal-tinted surfaces, with teal and
 * status hues lifted for contrast. Colors and sizes live only here.
 */
export type Palette = {
  teal: string;
  tealDark: string;
  tealSoft: string;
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
  onTeal: string;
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
  teal: '#0f766e',
  tealDark: '#075e57',
  tealSoft: '#e6f2ef',
  paper: '#f7f7f2',
  surface: '#ffffff',
  ink: '#17332f',
  muted: '#536963',
  line: '#dce6e2',
  lineSoft: '#edf1ef',
  red: '#a82720',
  redSoft: '#fcebe8',
  redBorder: '#f2ccc7',
  redInk: '#a82720',
  amber: '#9a5b05',
  amberSoft: '#fff4d6',
  green: '#16704e',
  greenSoft: '#e8f5ed',
  greenBorder: '#acd5c1',
  neutralBg: '#edf1f2',
  neutralText: '#526a70',
  nav: 'rgba(255,255,255,0.97)',
  topbar: 'rgba(247,247,242,0.96)',
  navInactive: '#536963',
  scrim: 'rgba(9,34,30,0.48)',
  onTeal: '#ffffff',
  disabled: '#9baca9',
  tipBg: '#fffbea',
  tipBorder: '#f3e7b8',
  tipIcon: '#f5d96e',
  smsOut: '#dff2eb',
  reserve: '#d2941a',
  trackBg: '#dbe6e2',
  heroFrom: '#0f766e',
  heroTo: '#095f59',
  signInFrom: '#eff8f5',
  brandFill: '#0f766e',
  inputBorder: '#bfd0cc',
  tabsBg: '#e9eeeb',
};

export const dark: Palette = {
  teal: '#2aa89d',
  tealDark: '#7fd6cb',
  tealSoft: '#143a36',
  paper: '#0d1f1c',
  surface: '#14292a',
  ink: '#e4f0ed',
  muted: '#92a9a5',
  line: '#244340',
  lineSoft: '#1c3835',
  red: '#ef7a70',
  redSoft: '#3b1f1d',
  redBorder: '#5e312d',
  redInk: '#f4a79f',
  amber: '#e5b155',
  amberSoft: '#3a2e12',
  green: '#6fcf9f',
  greenSoft: '#143527',
  greenBorder: '#376952',
  neutralBg: '#1d3436',
  neutralText: '#a6bfc4',
  nav: 'rgba(20,41,42,0.97)',
  topbar: 'rgba(13,31,28,0.96)',
  navInactive: '#8aa19d',
  scrim: 'rgba(0,0,0,0.6)',
  onTeal: '#0d1f1c',
  disabled: '#4d6764',
  tipBg: '#332c14',
  tipBorder: '#5a4d1f',
  tipIcon: '#6c5721',
  smsOut: '#1d4a40',
  reserve: '#e5b155',
  trackBg: '#244340',
  heroFrom: '#0f766e',
  heroTo: '#095f59',
  signInFrom: '#143a36',
  brandFill: '#0f766e',
  inputBorder: '#3a5a56',
  tabsBg: '#1a3330',
};

export const palettes = { light, dark } as const;

export const radius = { field: 14, card: 16, cardLg: 18, pill: 12, button: 14, sheet: 22, chip: 10 } as const;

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

export const layout = { topbar: 64, bottomNav: 76, fabBottom: 12, gutter: 18, scrollBottom: 110 } as const;

export const shadow = {
  segment: { boxShadow: '0 2px 7px rgba(22,50,46,0.09)' },
  chart: { boxShadow: '0 8px 24px rgba(23,51,47,0.08)' },
  message: { boxShadow: '0 3px 10px rgba(20,80,66,0.08)' },
  signInLogo: { boxShadow: '0 8px 24px rgba(15,118,110,0.25)' },
  signInCard: { boxShadow: '0 8px 32px rgba(22,54,49,0.09)' },
  card: { shadowColor: '#1b3833', shadowOpacity: 0.06, shadowRadius: 18, shadowOffset: { width: 0, height: 4 }, elevation: 2 },
  hero: { shadowColor: '#17332f', shadowOpacity: 0.08, shadowRadius: 24, shadowOffset: { width: 0, height: 8 }, elevation: 3 },
  cash: { shadowColor: '#0f766e', shadowOpacity: 0.22, shadowRadius: 28, shadowOffset: { width: 0, height: 10 }, elevation: 6 },
  fab: { shadowColor: '#0f766e', shadowOpacity: 0.3, shadowRadius: 22, shadowOffset: { width: 0, height: 8 }, elevation: 6 },
  button: { shadowColor: '#0f766e', shadowOpacity: 0.18, shadowRadius: 16, shadowOffset: { width: 0, height: 6 }, elevation: 2 },
} as const;
