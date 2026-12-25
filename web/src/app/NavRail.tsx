import { useEffect, useRef } from 'react'
import { NavLink, useLocation } from 'react-router'
import { APP_TITLE } from '../config.ts'
import { getBootMeta } from '../lib/runtime.ts'
import { NAV_ITEMS } from '../nav.ts'

/** 주 메뉴. 넓은 화면에서는 왼쪽 기둥이고, 좁으면 옆으로 미는 한 줄이 된다. */
export function NavRail() {
  const list = useRef<HTMLUListElement>(null)
  const { pathname } = useLocation()
  useEffect(() => {
    // 한 줄 메뉴에서는 지금 화면의 항목이 밖으로 밀려나 있을 수 있다.
    list.current?.querySelector('[aria-current="page"]')?.scrollIntoView({ block: 'nearest', inline: 'center' })
  }, [pathname])
  return (
    <div className="flex shrink-0 border-hairline max-lg:border-b lg:w-50 lg:flex-col lg:border-r print:hidden">
      <p className="px-6 pt-5 pb-2 font-bold max-lg:hidden">{APP_TITLE}</p>
      <nav aria-label="주 메뉴" className="min-w-0 overflow-auto lg:flex-1">
        <ul ref={list} className="flex gap-1 p-2 lg:flex-col lg:p-3">
          {NAV_ITEMS.map((item) => (
            <li key={item.name}>
              <NavLink
                to={item.path}
                end={item.path === '/'}
                data-testid={`nav-${item.name}`}
                className="flex min-h-9 items-center rounded-md px-3 whitespace-nowrap text-ink-2 hover:bg-raised hover:text-ink aria-[current=page]:bg-raised aria-[current=page]:font-bold aria-[current=page]:text-ink"
              >
                {item.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <p className="px-6 py-3 text-caption text-ink-2 max-lg:hidden">
        빌드 <span className="font-mono">{getBootMeta().build_id.slice(0, 7)}</span>
      </p>
    </div>
  )
}
