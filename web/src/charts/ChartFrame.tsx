import { type ReactNode, useState } from 'react'
import { AsOf } from '../components/ui/AsOf.tsx'
import { Button } from '../components/ui/Button.tsx'
import { type Column, DataTable } from '../components/ui/DataTable.tsx'
import { EmptyState } from '../components/ui/EmptyState.tsx'
import { CHART_CARD_HEIGHT_PX, CHART_MIN_POINTS } from '../config.ts'
import type { IsoInstant } from '../lib/time.ts'

export interface ChartFrameProps<Row> {
  id: string
  title: string
  /** 차트를 보지 않고도 알 수 있게 하는 한 문장(값을 담는다). */
  summary: string
  asOf?: IsoInstant | null
  height?: number
  /** 차트와 같은 자료의 표. */
  table: {
    caption: string
    columns: readonly Column<Row>[]
    rows: readonly Row[]
    rowKey: (row: Row) => string | number
  }
  /** 그릴 점의 수. 표에 차트 밖의 행이 섞여 있을 때만 넘긴다. */
  points?: number
  /** 차트 위 한 줄. 표를 볼 때는 숨는다. */
  readout?: ReactNode
  children: ReactNode
  footer?: ReactNode
}

/** 모든 차트의 틀: 제목, 기준 시각, 고정 높이의 그림, 같은 자료의 표. */
export function ChartFrame<Row>({
  id,
  title,
  summary,
  asOf,
  height = CHART_CARD_HEIGHT_PX,
  table,
  points = table.rows.length,
  readout,
  children,
  footer,
}: ChartFrameProps<Row>) {
  const [asTable, setAsTable] = useState(false)
  const drawable = points >= CHART_MIN_POINTS
  const showTable = asTable && table.rows.length > 0
  return (
    <div className="min-w-0">
      <div className="mb-1.5 flex min-h-8 flex-wrap items-center gap-x-3 gap-y-1">
        <h3 className="text-table text-ink-2">{title}</h3>
        {asOf !== undefined && <AsOf at={asOf} />}
        {table.rows.length > 0 && (
          <Button
            variant="ghost"
            className="no-print ml-auto text-table"
            onClick={() => setAsTable(!showTable)}
            data-testid="chart-table-toggle"
          >
            {showTable ? '차트로 보기' : '표로 보기'}
          </Button>
        )}
      </div>
      {showTable && <DataTable {...table} maxHeight={height} testId="chart-table" />}
      {!showTable && !drawable && (
        // 자료가 모여 차트로 바뀔 때 아래 내용이 밀리지 않게 자리를 잡아 둔다.
        <div className="flex items-center justify-center" style={{ minHeight: Math.min(height, CHART_CARD_HEIGHT_PX) }}>
          <EmptyState title="아직 그릴 자료가 부족합니다" hint={`점이 ${CHART_MIN_POINTS}개 이상 모이면 차트를 그립니다`} />
        </div>
      )}
      {!showTable && drawable && (
        <>
          {readout}
          <div role="img" aria-label={summary} style={{ height }} data-testid={`chart-${id}`}>
            {children}
          </div>
        </>
      )}
      {footer}
    </div>
  )
}
