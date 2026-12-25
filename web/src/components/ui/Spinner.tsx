/** 처리 중 표시. 움직임을 줄인 환경에서는 멈춘 고리로 남는다. */
export function Spinner({ label }: { label?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="1.15em"
      height="1.15em"
      fill="none"
      stroke="currentColor"
      strokeWidth={2.5}
      strokeLinecap="round"
      className="inline-block shrink-0 animate-spin motion-reduce:animate-none"
      role={label === undefined ? undefined : 'img'}
      aria-label={label}
      aria-hidden={label === undefined ? true : undefined}
    >
      <path d="M12 3a9 9 0 1 0 9 9" />
    </svg>
  )
}
