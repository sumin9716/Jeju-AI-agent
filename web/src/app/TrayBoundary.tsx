import { Component, type ReactNode } from 'react'
import { Banner, Button } from '../components/ui/index.ts'

/**
 * 승인함의 오류 경계. 승인함은 화면이 아니라 셸에 붙어 있어, 던진 오류나 받지 못한 청크를
 * 여기서 막지 않으면 긴급 정지 버튼까지 함께 사라진다.
 */
export class TrayBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false }

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true }
  }

  override render(): ReactNode {
    if (!this.state.failed) return this.props.children
    return (
      <div className="border-b border-hairline px-4 py-2 print:hidden">
        <Banner
          tone="serious"
          role="alert"
          title="승인함을 열지 못했습니다 — 새로 고침하세요"
          action={
            <Button icon="refresh" onClick={() => window.location.reload()}>
              새로 고침
            </Button>
          }
        />
      </div>
    )
  }
}
