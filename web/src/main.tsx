import './index.css'
import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { BootGate } from './auth/BootGate.tsx'
import { installAuthHooks } from './auth/session.ts'
import { createQueryClient } from './lib/query.ts'
import { routes } from './router.tsx'

const queryClient = createQueryClient()
installAuthHooks(queryClient)
const router = createBrowserRouter(routes)

const root = document.getElementById('root')
if (root === null) throw new Error('index.html에 #root가 없습니다')
createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BootGate>
        <RouterProvider router={router} />
      </BootGate>
    </QueryClientProvider>
  </StrictMode>,
)
