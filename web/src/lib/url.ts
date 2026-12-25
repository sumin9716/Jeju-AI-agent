/** 화면을 정의하는 값(탭·필터·선택)을 URL 질의에 둔다. 새로 고침과 링크 공유에서 같은 화면이 열린다. */
import { useCallback, useMemo } from 'react'
import { useSearchParams } from 'react-router'

/**
 * 같은 틱에 잇달아 부른 변경을 이어 붙인다. 라우터의 갱신 함수는 렌더 시점의 질의를 주므로,
 * 이것이 없으면 "필터 초기화"처럼 여러 값을 한꺼번에 바꿀 때 마지막 것만 남는다.
 */
let pending: URLSearchParams | null = null

/** `null`을 주면 지운다. 뒤로 가기에 필터 변경이 쌓이지 않게 replace로 이동한다. */
export function useQueryParam(name: string, fallback: string): [string, (v: string | null) => void] {
  const [params, setParams] = useSearchParams()
  const set = useCallback(
    (v: string | null) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(pending ?? prev)
          if (v === null) next.delete(name)
          else next.set(name, v)
          if (pending === null) {
            queueMicrotask(() => {
              pending = null
            })
          }
          pending = next
          return next
        },
        { replace: true },
      )
    },
    [name, setParams],
  )
  return [params.get(name) ?? fallback, set]
}

/** 쉼표로 이은 목록. 빈 목록이면 질의에서 지운다. */
export function useQueryList(name: string): [string[], (v: string[]) => void] {
  const [raw, setRaw] = useQueryParam(name, '')
  const values = useMemo(() => raw.split(',').filter((x) => x !== ''), [raw])
  const set = useCallback((v: string[]) => setRaw(v.length === 0 ? null : v.join(',')), [setRaw])
  return [values, set]
}
