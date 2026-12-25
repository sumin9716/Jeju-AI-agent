/** 주 메뉴. 순서가 곧 화면의 순서다. */
export type FeatureName =
  | 'overview'
  | 'positions'
  | 'orders'
  | 'decisions'
  | 'market'
  | 'risk'
  | 'activity'
  | 'reports'
  | 'system'

export interface NavItem {
  name: FeatureName
  path: string
  label: string
}

export const NAV_ITEMS: readonly NavItem[] = [
  { name: 'overview', path: '/', label: '개요' },
  { name: 'positions', path: '/positions', label: '포지션' },
  { name: 'orders', path: '/orders', label: '주문·체결' },
  { name: 'decisions', path: '/decisions', label: '판단 기록' },
  { name: 'market', path: '/market', label: '시세' },
  { name: 'risk', path: '/risk', label: '리스크·제어' },
  { name: 'activity', path: '/activity', label: '활동 로그' },
  { name: 'reports', path: '/reports', label: '리포트' },
  { name: 'system', path: '/system', label: '시스템' },
]
