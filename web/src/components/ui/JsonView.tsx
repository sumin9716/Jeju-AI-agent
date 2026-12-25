import { TextBlock } from './TextBlock.tsx'

export interface JsonViewProps {
  value: unknown
  /** 참이면 접어 두고 누를 때 펼친다. */
  collapsed?: boolean
}

/** 모양을 정하지 않은 JSON을 들여쓰기만 해서 보인다. */
export function JsonView({ value, collapsed = false }: JsonViewProps) {
  // null은 "값 없음"이다. 글자 null로 보이지 않게 TextBlock의 대시로 넘긴다.
  const body = <TextBlock text={value === null || value === undefined ? null : JSON.stringify(value, null, 2)} />
  if (!collapsed) return body
  return (
    <details>
      <summary className="cursor-pointer text-table/8 text-ink-2 hover:text-ink">JSON 보기</summary>
      {body}
    </details>
  )
}
