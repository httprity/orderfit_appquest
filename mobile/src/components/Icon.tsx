import { SymbolView, type SFSymbol } from 'expo-symbols';
import { Platform } from 'react-native';
import Svg, { Circle, Path } from 'react-native-svg';

export type IconName =
  | 'home' | 'plus' | 'message' | 'wallet' | 'back' | 'check' | 'alert' | 'clock' | 'send' | 'shield' | 'chevron' | 'signal' | 'store' | 'receipt'
  | 'list' | 'cash' | 'more' | 'order' | 'bag' | 'phone' | 'lock' | 'user' | 'info' | 'close' | 'eye' | 'eyeOff';

type Shape = { d: string } | { circle: [number, number, number] };

const symbols: Record<IconName, SFSymbol> = {
  home: 'house', plus: 'plus', message: 'bubble.left', wallet: 'wallet.pass',
  back: 'chevron.backward', check: 'checkmark', alert: 'exclamationmark.triangle',
  clock: 'clock', send: 'paperplane', shield: 'shield', chevron: 'chevron.forward',
  signal: 'chart.bar', store: 'building.2', receipt: 'doc.text', list: 'list.bullet',
  cash: 'banknote', more: 'ellipsis', order: 'doc.text', bag: 'bag', phone: 'iphone',
  lock: 'lock', user: 'person', info: 'info.circle', close: 'xmark',
  eye: 'eye', eyeOff: 'eye.slash',
};

const home: Shape[] = [{ d: 'M3 10.5 12 3l9 7.5' }, { d: 'M5.5 9.5V21h13V9.5M9 21v-7h6v7' }];
const wallet: Shape[] = [{ d: 'M4 6.5h14a2 2 0 0 1 2 2V19H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h12' }, { d: 'M16 11h5v5h-5a2.5 2.5 0 0 1 0-5Z' }];
const receipt: Shape[] = [{ d: 'M6 3h12v18l-3-2-3 2-3-2-3 2V3Z' }, { d: 'M9 8h6M9 12h6M9 16h3' }];
const store: Shape[] = [{ d: 'M4 10v10h16V10M3 10l2-6h14l2 6' }, { d: 'M8 20v-6h8v6M3 10c1 2 4 2 5 0 1 2 4 2 5 0 1 2 4 2 5 0 1 2 3 2 3 0' }];

// Paths from the Figma Make prototype; the last group (list, more, phone, lock, user, info, close) is not in the prototype and is drawn in the same 24px / 1.8 stroke style.
const shapes: Record<IconName, Shape[]> = {
  eye: [{ d: 'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z' }, { circle: [12, 12, 3] }],
  eyeOff: [{ d: 'm3 3 18 18M10 5.2q7.5-1.1 12 6.8a20 20 0 0 1-4 4.6M14.2 18.8C6.8 20 2 12 2 12a21 21 0 0 1 4.4-5.1' }],
  home,
  plus: [{ d: 'M12 5v14M5 12h14' }],
  message: [{ d: 'M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4Z' }, { d: 'M8 9h8M8 13h5' }],
  wallet,
  back: [{ d: 'm15 18-6-6 6-6' }],
  check: [{ d: 'm5 12 4 4L19 6' }],
  alert: [{ d: 'M12 4 3 20h18L12 4Z' }, { d: 'M12 9v5M12 17h.01' }],
  clock: [{ circle: [12, 12, 9] }, { d: 'M12 7v5l3 2' }],
  send: [{ d: 'm3 3 18 9-18 9 3-9-3-9Z' }, { d: 'M6 12h15' }],
  shield: [{ d: 'M12 3 5 6v5c0 5 3 8 7 10 4-2 7-5 7-10V6l-7-3Z' }, { d: 'm9 12 2 2 4-5' }],
  chevron: [{ d: 'm9 18 6-6-6-6' }],
  signal: [{ d: 'M5 12v7M10 9v10M15 6v13M20 3v16' }],
  store,
  receipt,
  cash: wallet,
  order: receipt,
  bag: store,
  list: [{ d: 'M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01' }],
  more: [{ d: 'M5 12h.01M12 12h.01M19 12h.01' }],
  phone: [{ d: 'M7 2h10v20H7z' }, { d: 'M11 18h2' }],
  lock: [{ d: 'M6 11h12v10H6z' }, { d: 'M8 11V7a4 4 0 0 1 8 0v4' }],
  user: [{ circle: [12, 8, 4] }, { d: 'M4 21a8 8 0 0 1 16 0' }],
  info: [{ circle: [12, 12, 9] }, { d: 'M12 11v6M12 7.5h.01' }],
  close: [{ d: 'M6 6l12 12M18 6L6 18' }],
};

export function Icon({ name, size = 20, color = '#000', stroke = 1.8 }: { name: IconName; size?: number; color?: string; stroke?: number }) {
  if (Platform.OS === 'ios') {
    return <SymbolView name={symbols[name]} size={size} tintColor={color} weight={stroke >= 2 ? 'semibold' : 'regular'} />;
  }
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      {shapes[name].map((s, i) =>
        'd' in s ? (
          <Path key={i} d={s.d} stroke={color} strokeWidth={stroke} strokeLinecap="round" strokeLinejoin="round" />
        ) : (
          <Circle key={i} cx={s.circle[0]} cy={s.circle[1]} r={s.circle[2]} stroke={color} strokeWidth={stroke} />
        ),
      )}
    </Svg>
  );
}
