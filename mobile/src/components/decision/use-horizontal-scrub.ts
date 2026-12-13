import { useRef } from 'react';
import { Platform, type ViewProps } from 'react-native';

type Pointer = Parameters<NonNullable<ViewProps['onPointerDown']>>[0];

/** Let vertical scrolling win. Scrub only once the interaction moves horizontally. */
export function useHorizontalScrub(seek: (offset: number) => void): ViewProps {
  const origin = useRef({ x: 0, y: 0, offset: 0 });
  const tracking = useRef(false);

  function horizontal(x: number, y: number) {
    const dx = Math.abs(x - origin.current.x);
    return dx > 5 && dx > Math.abs(y - origin.current.y);
  }

  if (Platform.OS === 'web') {
    return {
      style: { touchAction: 'pan-y' } as ViewProps['style'],
      onPointerDown: (event: Pointer) => {
        const pointer = event.nativeEvent as typeof event.nativeEvent & { offsetX: number };
        const box = (event.currentTarget as unknown as { getBoundingClientRect?: () => { left: number } }).getBoundingClientRect?.();
        const offset = Number.isFinite(pointer.offsetX) ? pointer.offsetX : box ? pointer.pageX - box.left - window.scrollX : Number.NaN;
        origin.current = { x: pointer.pageX, y: pointer.pageY, offset };
        tracking.current = Number.isFinite(offset);
      },
      onPointerMove: (event: Pointer) => {
        const { pageX, pageY, buttons } = event.nativeEvent;
        if (tracking.current && buttons !== 0 && horizontal(pageX, pageY)) {
          seek(origin.current.offset + pageX - origin.current.x);
        }
      },
      onPointerUp: () => { tracking.current = false; },
      onPointerCancel: () => { tracking.current = false; },
    };
  }

  return {
    onTouchStart: ({ nativeEvent: event }) => {
      origin.current = { x: event.pageX, y: event.pageY, offset: event.locationX };
    },
    onMoveShouldSetResponderCapture: ({ nativeEvent: event }) => horizontal(event.pageX, event.pageY),
    onResponderMove: ({ nativeEvent: event }) => seek(origin.current.offset + event.pageX - origin.current.x),
  };
}
