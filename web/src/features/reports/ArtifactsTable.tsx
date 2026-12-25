import { useState } from 'react'
import { downloadArtifact } from '../../api/client.ts'
import { isApiError } from '../../api/errors.ts'
import { Button, type Column, CopyButton, DataTable, EmptyState, EnumChip } from '../../components/ui/index.ts'
import { DASH, fmtBytes } from '../../lib/format.ts'
import { API_ERROR_LABEL, ARTIFACT_KIND_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { fmtDate, fmtDateTime } from '../../lib/time.ts'
import { pushToast } from '../../lib/toast.ts'

type Artifact = Schemas['ArtifactOut']

/** 며칠 치만 내보내도 수십 개가 된다. 표 안에서 스크롤해 화면이 끝없이 길어지지 않게 한다. */
const MAX_HEIGHT_PX = 420

const COLUMNS: readonly Column<Artifact>[] = [
  { id: 'name', header: '파일 이름', cell: (a) => <code className="font-mono">{fileNameOf(a)}</code> },
  { id: 'kind', header: '종류', cell: (a) => <EnumChip value={a.kind} labels={ARTIFACT_KIND_LABEL} /> },
  {
    id: 'date',
    header: '거래일',
    cell: (a) => <span className="whitespace-nowrap tabular-nums">{fmtDate(a.trade_date)}</span>,
  },
  { id: 'size', header: '크기', align: 'right', cell: (a) => fmtBytes(a.size_bytes) },
  {
    id: 'created',
    header: '생성 시각',
    cell: (a) => (
      <time dateTime={a.created_at} className="whitespace-nowrap tabular-nums">
        {fmtDateTime(a.created_at)}
      </time>
    ),
  },
  {
    id: 'hash',
    header: '해시',
    cell: (a) => (
      <span className="inline-flex items-center gap-1 whitespace-nowrap" title={a.sha256}>
        <code className="font-mono">{a.sha256.slice(0, 12)}</code>
        <CopyButton text={a.sha256} />
      </span>
    ),
  },
  { id: 'download', header: <span className="sr-only">내려받기</span>, align: 'right', cell: (a) => <Download artifact={a} /> },
]

function fileNameOf(artifact: Artifact): string {
  return artifact.rel_path.split('/').at(-1) ?? artifact.rel_path
}

/** 서버가 남긴 파일의 목록. */
export function ArtifactsTable({ artifacts }: { artifacts: readonly Artifact[] }) {
  return (
    <DataTable
      caption="내보낸 파일 목록"
      columns={COLUMNS}
      rows={artifacts}
      rowKey={(a) => a.id}
      maxHeight={MAX_HEIGHT_PX}
      empty={<EmptyState title="만들어진 파일이 없습니다" />}
    />
  )
}

/** 받을 수 있는지는 서버가 정한다(`downloadable`). 지워진 파일은 기록만 남는다. */
function Download({ artifact }: { artifact: Artifact }) {
  const [pending, setPending] = useState(false)
  if (!artifact.downloadable) {
    return <span className="text-ink-2">{artifact.deleted_at === null ? DASH : '삭제됨'}</span>
  }
  const name = fileNameOf(artifact)
  const download = async () => {
    setPending(true)
    try {
      await downloadArtifact(artifact.id, name)
    } catch (error) {
      const reason = isApiError(error) ? API_ERROR_LABEL[error.code] : String(error)
      pushToast({
        tone: 'serious',
        title: `파일을 내려받지 못했습니다: ${name}`,
        body: reason,
        // 접힌 토스트는 처음의 글을 지킨다. 이유가 바뀌었으면 새로 띄워야 보인다.
        collapseKey: `download:${artifact.id}:${reason}`,
      })
    } finally {
      setPending(false)
    }
  }
  return (
    <Button size="sm" icon="download" pending={pending} aria-label={`${name} 내려받기`} onClick={() => void download()}>
      내려받기
    </Button>
  )
}
