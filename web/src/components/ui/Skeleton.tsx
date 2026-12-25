/** 줄 길이를 달리해 표가 아니라 글이 올 자리처럼 보이게 한다. */
const WIDTHS = ['92%', '78%', '85%', '64%'] as const

/** 첫 데이터를 기다리는 동안의 뼈대. */
export function Skeleton({ lines = 3 }: { lines?: number }) {
  return (
    // `relative`가 숨긴 글자를 가둔다. 없으면 화면 아래쪽의 뼈대가 문서를 늘린다.
    <div role="status" className="relative grid gap-3 py-1">
      <span className="sr-only">불러오는 중</span>
      {Array.from({ length: lines }, (_, i) => (
        <div
          key={i}
          className="h-3.5 animate-pulse rounded bg-grid motion-reduce:animate-none"
          style={{ width: WIDTHS[i % WIDTHS.length] }}
        />
      ))}
    </div>
  )
}
