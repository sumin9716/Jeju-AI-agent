/** 화면 하나의 오류 경계. 화면이 던져도 셸과 긴급 정지 버튼은 남는다. */
import { useLocation, useNavigate, useRouteError } from 'react-router'
import { Banner, Button, ErrorPanel } from '../components/ui/index.ts'

/** 배포로 이름이 바뀐 청크를 옛 화면이 찾을 때의 문구(브라우저마다 다르다). */
const CHUNK_FAILURE =
  /dynamically imported module|importing a module script failed|unable to preload css|loading chunk/i

export function RouteError() {
  const error = useRouteError()
  const navigate = useNavigate()
  const location = useLocation()
  const stale = error instanceof Error && CHUNK_FAILURE.test(error.message)
  return (
    <section data-testid="route-error" role="alert" className="max-w-3xl p-4 in-[main]:p-0">
      <h1 className="mb-4 text-title font-bold">화면 오류</h1>
      {stale ? (
        <Banner
          tone="warning"
          title="새 버전이 배포됐을 수 있습니다"
          action={
            <Button variant="primary" icon="refresh" onClick={() => window.location.reload()}>
              새로 고침
            </Button>
          }
        >
          화면을 새로 고쳐 최신 버전을 받으세요.
        </Banner>
      ) : (
        // 라우터는 이동이 있어야 오류를 푼다. 같은 주소로 다시 가서 화면을 새로 그려 본다.
        <ErrorPanel
          error={error}
          onRetry={() => void navigate(location, { replace: true, state: location.state as unknown })}
        />
      )}
    </section>
  )
}
