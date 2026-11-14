import Svg, { Circle, Path, Rect } from 'react-native-svg';

export type IconName = 'home' | 'list' | 'cash' | 'more' | 'plus' | 'back' | 'check' | 'alert' | 'send' | 'clock' | 'chevron' | 'order' | 'bag' | 'phone' | 'lock' | 'user' | 'info' | 'close';

const P: Record<IconName, string> = {
  home: 'M3 11l9-8 9 8v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z',
  list: 'M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01',
  cash: 'M2 7h20v10H2zM12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z',
  more: 'M5 12h.01M12 12h.01M19 12h.01',
  plus: 'M12 5v14M5 12h14',
  back: 'M15 5l-7 7 7 7',
  check: 'M5 12.5l4.5 4.5L19 7.5',
  alert: 'M12 4l10 17H2zM12 10v5M12 18h.01',
  send: 'M22 2L11 13M22 2l-7 20-4-9-9-4z',
  clock: 'M12 7v5l3 2',
  chevron: 'M9 5l7 7-7 7',
  order: 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6',
  bag: 'M5 8h14l-1 12H6zM9 8a3 3 0 0 1 6 0',
  phone: 'M7 2h10v20H7zM11 18h2',
  lock: 'M6 11h12v10H6zM8 11V7a4 4 0 0 1 8 0v4',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0',
  info: 'M12 11v6M12 7.5h.01',
  close: 'M6 6l12 12M18 6L6 18',
};

export function Icon({ name, size = 21, color = '#000', stroke = 2 }: { name: IconName; size?: number; color?: string; stroke?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path d={P[name]} stroke={color} strokeWidth={stroke} strokeLinecap="round" strokeLinejoin="round" />
      {name === 'clock' || name === 'info' ? <Circle cx={12} cy={12} r={9} stroke={color} strokeWidth={stroke} /> : null}
      {name === 'phone' ? <Rect x={0} y={0} width={0} height={0} /> : null}
    </Svg>
  );
}
