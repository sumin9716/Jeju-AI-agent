import { Link } from 'react-router'

export function NotFound() {
  return (
    <section data-testid="page-not-found" className="flex flex-col items-start gap-3 py-6">
      <h1 className="text-title font-bold">없는 경로입니다</h1>
      <p className="text-ink-2">주소를 확인하거나 메뉴에서 화면을 고르세요.</p>
      <Link to="/" className="btn">
        개요로 가기
      </Link>
    </section>
  )
}
