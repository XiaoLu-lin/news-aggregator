import { act, renderHook } from '@testing-library/react'
import { expect, it } from 'vitest'
import { ThemeProvider, useTheme } from './useTheme'

it('默认亮色，切换后持久化并在重新挂载时恢复', () => {
  const mount = () => renderHook(useTheme, { wrapper: ThemeProvider })
  const first = mount()
  expect(first.result.current.theme).toBe('light')
  act(() => first.result.current.toggle())
  expect(document.documentElement.classList.contains('dark')).toBe(true)
  expect(localStorage.getItem('theme')).toBe('dark')
  first.unmount()
  const second = mount()
  expect(second.result.current.theme).toBe('dark')
  act(() => second.result.current.toggle())
  expect(document.documentElement.classList.contains('dark')).toBe(false)
})
