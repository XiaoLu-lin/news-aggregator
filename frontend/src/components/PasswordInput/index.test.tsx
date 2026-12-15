import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { PasswordInput } from '@/components'

it('切换密码可见性不会提交表单或清空输入', async () => {
  const submit = vi.fn()
  render(<form onSubmit={submit}><PasswordInput aria-label="密码" /></form>)
  const input = screen.getByLabelText<HTMLInputElement>('密码')
  await userEvent.type(input, 'example')
  await userEvent.click(screen.getByLabelText('显示密码'))
  expect(input.type).toBe('text')
  await userEvent.click(screen.getByLabelText('隐藏密码'))
  expect(input.type).toBe('password')
  expect(input.value).toBe('example')
  expect(submit).not.toHaveBeenCalled()
})
