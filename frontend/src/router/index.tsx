import { createBrowserRouter, Navigate } from 'react-router-dom'
import { AppLayout } from '../layouts/AppLayout'
import { CalendarPage } from '../pages/CalendarPage'
import { NewsPage } from '../pages/NewsPage'

/** 路由表：两个一级页面，未知路径回首页。 */
export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppLayout />,
    children: [
      { index: true, element: <NewsPage /> },
      { path: 'calendar', element: <CalendarPage /> },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])
