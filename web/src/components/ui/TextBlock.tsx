import { useState } from 'react'
import { TEXT_PREVIEW_CHARS } from '../../config.ts'
import { DASH, fmtInt } from '../../lib/format.ts'
import { Button } from './Button.tsx'

export interface TextBlockProps {
  text: string | null
  /** 넘으면 접어 둔다. */
  maxChars?: number
}

/** 앞부분. 이모지 같은 대리 쌍의 가운데를 자르지 않는다. */
function head(text: string, maxChars: number): string {
  const cut = text.slice(0, maxChars)
  return /[\uD800-\uDBFF]$/.test(cut) ? cut.slice(0, -1) : cut
}

/** 서버가 준 긴 글(프롬프트, 응답, 브로커 본문). 어떤 내용이든 글자 그대로 보인다. */
export function TextBlock({ text, maxChars = TEXT_PREVIEW_CHARS }: TextBlockProps) {
  const [expanded, setExpanded] = useState(false)
  if (text === null) return <span className="text-ink-2">{DASH}</span>
  const long = text.length > maxChars
  return (
    <div className="min-w-0">
      <pre className="max-h-[480px] overflow-auto rounded-md border border-hairline bg-plane p-3 font-mono text-caption whitespace-pre-wrap print:max-h-none">
        {long && !expanded ? `${head(text, maxChars)}…` : text}
      </pre>
      {long && (
        <Button variant="ghost" className="no-print mt-1" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
          {expanded ? '접기' : `전체 보기 (${fmtInt(text.length)}자)`}
        </Button>
      )}
    </div>
  )
}
