import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { getBootMeta, runtime } from '../lib/runtime.ts'
import { META } from '../test/fixtures/meta.ts'
import { makeTestQueryClient } from '../test/render.tsx'
import { apiError, stubApi } from '../test/stubApi.ts'
import { BootGate } from './BootGate.tsx'

/** 자식은 그려지는 순간 메타를 읽는다. 관문이 먼저 채우지 않으면 여기서 던진다. */
function Child() {
  return <p>프로필 {getBootMeta().profile}</p>
}

function renderGate() {
  return render(
    <QueryClientProvider client={makeTestQueryClient()}>
      <BootGate>
        <Child />
      </BootGate>
    </QueryClientProvider>,
  )
}

it('meta_failure_blocks_everything', async () => {
  const stub = stubApi({ 'GET /api/meta': apiError(503, 'ledger_unavailable') })
  renderGate()
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('원장이 잠시 응답하지 않습니다')
  expect(alert).toHaveTextContent('req-stub')
  expect(screen.queryByText(/프로필/)).not.toBeInTheDocument()
  expect(runtime.get().meta).toBeNull()

  stub.set('GET /api/meta', META)
  await userEvent.setup().click(screen.getByRole('button', { name: '다시 시도' }))
  expect(await screen.findByText('프로필 sim-live')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('meta_set_before_children', async () => {
  stubApi({ 'GET /api/meta': { ...META, profile: 'mock-live', env: 'mock' } })
  renderGate()
  expect(screen.getByRole('status')).toHaveTextContent('연결 중…')
  expect(await screen.findByText('프로필 mock-live')).toBeInTheDocument()
  expect(runtime.get().meta).toMatchObject({ profile: 'mock-live', env: 'mock' })
})
