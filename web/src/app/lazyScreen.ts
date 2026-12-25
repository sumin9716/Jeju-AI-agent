import type { ComponentType } from 'react'
import type { RouteObject } from 'react-router'
import { RouteError } from './RouteError.tsx'

/**
 * 지연 로드하는 화면 하나의 경로 속성. 화면마다 오류 경계를 따로 둔다.
 *
 * 청크를 받지 못하면 그 오류를 던지는 컴포넌트를 대신 준다. 라우터(7.18)는 `lazy`가 거절된 경로를
 * 그릴 목록에서 빼므로, 거절을 그대로 넘기면 오류 경계까지 사라져 본문이 말없이 빈다.
 */
export function lazyScreen(load: () => Promise<ComponentType>): Pick<RouteObject, 'lazy' | 'ErrorBoundary'> {
  return {
    ErrorBoundary: RouteError,
    lazy: async () => {
      try {
        return { Component: await load() }
      } catch (error) {
        return {
          Component: () => {
            throw error
          },
        }
      }
    },
  }
}
