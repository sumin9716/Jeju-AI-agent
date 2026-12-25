/** 체결 행의 칸. 체결 목록과 주문 창이 같은 규칙으로 그린다. */
import { type Column, EnumChip, SignedNumber } from '../../components/ui/index.ts'
import { DASH, fmtKRW, fmtPrice, fmtQty, fmtSignedKRW } from '../../lib/format.ts'
import { FILL_KIND_LABEL, FILL_SOURCE_LABEL } from '../../lib/labels.ts'
import type { Schemas } from '../../lib/schema.ts'
import { Charge, Estimated } from './parts.tsx'

type Fill = Schemas['FillOut']

/** 정정 행의 금액은 앞서 기장한 값과의 차이라 부호를 붙인다. */
const money = (f: Fill, value: number) => (f.kind === 'ADJ' ? fmtSignedKRW(value) : fmtKRW(value))

export const QTY: Column<Fill> = {
  id: 'qty',
  header: '수량',
  align: 'right',
  cell: (f) => (f.kind === 'ADJ' ? DASH : fmtQty(f.qty)),
}
export const PRICE: Column<Fill> = {
  id: 'price',
  header: '가격',
  align: 'right',
  cell: (f) => (
    <>
      {fmtPrice(f.price)}
      {f.price !== null && f.price_estimated && <Estimated />}
    </>
  ),
}
export const AMOUNT: Column<Fill> = {
  id: 'amount',
  header: '금액',
  align: 'right',
  cell: (f) => money(f, f.amount_krw),
}
export const FEE: Column<Fill> = {
  id: 'fee',
  header: '수수료',
  align: 'right',
  cell: (f) => <Charge value={money(f, f.fee_krw)} source={f.fee_tax_source} />,
}
export const TAX: Column<Fill> = {
  id: 'tax',
  header: '세금',
  align: 'right',
  cell: (f) => <Charge value={money(f, f.tax_krw)} source={f.fee_tax_source} />,
}
export const PNL: Column<Fill> = {
  id: 'pnl',
  header: '실현 손익',
  align: 'right',
  cell: (f) => <SignedNumber value={f.realized_pnl_krw} kind="krw" />,
}
export const KIND: Column<Fill> = {
  id: 'kind',
  header: '종류',
  cell: (f) => <EnumChip value={f.kind} labels={FILL_KIND_LABEL} tones={{ ADJ: 'info' }} />,
}
export const SOURCE: Column<Fill> = {
  id: 'source',
  header: '출처',
  cell: (f) => <span className="whitespace-nowrap">{FILL_SOURCE_LABEL[f.source]}</span>,
}
