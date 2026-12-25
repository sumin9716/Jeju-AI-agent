import { useLocation, useNavigate, useParams } from 'react-router'
import { PageHeader, Tabs } from '../../components/ui/index.ts'
import { useQueryParam } from '../../lib/url.ts'
import { AttentionStrip } from './AttentionStrip.tsx'
import { FillsTable } from './FillsTable.tsx'
import { IntentDetail } from './IntentDetail.tsx'
import { IntentsTable } from './IntentsTable.tsx'
import { OrderPanel } from './OrderPanel.tsx'
import { OrdersTable } from './OrdersTable.tsx'

const TABS = [
  { id: 'orders', label: '주문' },
  { id: 'intents', label: '의도' },
  { id: 'fills', label: '체결' },
] as const

function Lists() {
  const navigate = useNavigate()
  const { search } = useLocation()
  const [tab, setTab] = useQueryParam('tab', 'orders')
  const [, setOrder] = useQueryParam('order', '')
  const openOrder = (id: number) => setOrder(String(id))

  let table = <OrdersTable onOpen={openOrder} />
  if (tab === 'intents') {
    // 상세에서 돌아왔을 때 같은 목록이 보이도록 질의를 이어 준다.
    table = <IntentsTable onOpen={(id) => void navigate(`/orders/${id}${search}`)} />
  } else if (tab === 'fills') {
    table = <FillsTable onOpenOrder={openOrder} />
  }
  return (
    <>
      <PageHeader title="주문·체결" />
      <AttentionStrip />
      <Tabs tabs={TABS} active={TABS.some((t) => t.id === tab) ? tab : 'orders'} onChange={setTab} />
      {table}
    </>
  )
}

/** 주문, 의도, 체결. 주소에 의도 번호가 있으면 그 의도의 상세이고, 어느 쪽에서든 주문 창을 열 수 있다. */
export function OrdersPage() {
  const { intentId } = useParams()
  return (
    <section data-testid="page-orders">
      {intentId === undefined ? <Lists /> : <IntentDetail key={intentId} intentId={intentId} />}
      <OrderPanel />
    </section>
  )
}
