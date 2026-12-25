import { useQuery } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { q } from '../../api/keys.ts'
import { Button, Card, JsonView, KeyValueList, QueryBoundary } from '../../components/ui/index.ts'
import { fmtInt } from '../../lib/format.ts'
import type { Schemas } from '../../lib/schema.ts'
import { Moment, Mono, NoSnapshot, SnapshotText } from './parts.tsx'

type Run = Schemas['RunOut']

/** 모델이 본 입력. 크기가 커서 펼칠 때 읽는다. */
export function SnapshotPanel({ run }: { run: Run }) {
  const [open, setOpen] = useState(false)
  const bodyId = useId()
  return (
    <Card
      title="입력 스냅샷"
      actions={
        <Button
          size="sm"
          icon={open ? 'chevron-down' : 'chevron-right'}
          aria-expanded={open}
          aria-controls={open ? bodyId : undefined}
          onClick={() => setOpen(!open)}
        >
          {open ? '접기' : '펼치기'}
        </Button>
      }
    >
      {open ? (
        <div id={bodyId}>
          {/* 스냅샷은 폴링하지 않는다. 도는 중에 "아직 없다"를 받았으면 상태가 바뀔 때 다시 묻는다. */}
          <Snapshot key={run.status} run={run} />
        </div>
      ) : (
        <p className="text-table text-ink-2">모델이 판단할 때 읽은 시세·보유·한도를 글자 그대로 보관한 기록입니다.</p>
      )}
    </Card>
  )
}

/** 마운트될 때 조회한다. 접혀 있으면 그리지 않으므로 요청도 없다. */
function Snapshot({ run }: { run: Run }) {
  const query = useQuery(q.runs.snapshot(run.run_id))
  return (
    <QueryBoundary query={query} missing={<NoSnapshot run={run} />}>
      {(snapshot) => (
        <div className="flex flex-col gap-4">
          <KeyValueList
            columns={3}
            items={[
              { label: '기준 시각', value: <Moment at={snapshot.as_of} /> },
              { label: '추정 토큰', value: fmtInt(snapshot.token_estimate) },
              { label: '피처 버전', value: <Mono text={snapshot.feature_version} /> },
            ]}
          />
          <SnapshotText text={snapshot.rendered_text} />
          <JsonView value={snapshot.context} collapsed />
        </div>
      )}
    </QueryBoundary>
  )
}
