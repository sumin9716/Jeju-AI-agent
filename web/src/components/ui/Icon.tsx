export type IconName =
  | 'alert'
  | 'check'
  | 'x'
  | 'info'
  | 'pause'
  | 'play'
  | 'stop'
  | 'refresh'
  | 'download'
  | 'chevron-right'
  | 'chevron-down'
  | 'clock'
  | 'copy'
  | 'link'

const CIRCLE = 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z'

/** 24×24 격자의 선 그림. */
const PATHS: Record<IconName, string> = {
  alert: 'M12 3.5 2.5 20.5h19L12 3.5ZM12 10v4.5M12 17.5h.01',
  check: 'M4.5 12.5l5 5 10-11',
  x: 'M6 6l12 12M18 6 6 18',
  info: `${CIRCLE}M12 11v5.5M12 7.5h.01`,
  pause: 'M8.5 5v14M15.5 5v14',
  play: 'M7 4.5v15L19.5 12 7 4.5Z',
  stop: 'M8.3 3h7.4L21 8.3v7.4L15.7 21H8.3L3 15.7V8.3L8.3 3ZM8 12h8',
  refresh: 'M20 12a8 8 0 1 1-2.5-5.8M20 3.5v5h-5',
  download: 'M12 4v11M7 10.5l5 5 5-5M5 20h14',
  'chevron-right': 'M9 5l7 7-7 7',
  'chevron-down': 'M5 9l7 7 7-7',
  clock: `${CIRCLE}M12 7v5l3.5 2`,
  copy: 'M9 9h11v11H9V9ZM5.5 15H4V4h11v1.5',
  link: 'M10 14a4 4 0 0 0 5.7 0l3-3A4 4 0 0 0 13 5.3l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1',
}

/** 크기는 글자를 따라간다. `label`이 없으면 옆 글자를 꾸미는 그림이므로 낭독하지 않는다. */
export function Icon({ name, label }: { name: IconName; label?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="1.15em"
      height="1.15em"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className="inline-block shrink-0"
      role={label === undefined ? undefined : 'img'}
      aria-label={label}
      aria-hidden={label === undefined ? true : undefined}
    >
      <path d={PATHS[name]} />
    </svg>
  )
}
