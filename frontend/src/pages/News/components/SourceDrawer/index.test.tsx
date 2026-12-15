import type { ReactNode } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { source } from '@/test/news'
import { SourceDrawer } from '..'

const api = vi.hoisted(() => ({ patch: vi.fn(), reorder: vi.fn(), remove: vi.fn() }))
vi.mock('@/api-services/modules/news', () => ({
  patchSource: { fetch: api.patch },
  reorderSources: { fetch: api.reorder },
  deleteSource: { fetch: api.remove },
}))

// jsdom 没有布局，模拟拖动结束事件，保留实际排序和提交逻辑。
vi.mock('@dnd-kit/core', async importOriginal => {
  const core = await importOriginal<typeof import('@dnd-kit/core')>()
  type Props = { children: ReactNode, onDragEnd: (event: { active: { id: string }, over: { id: string } }) => void }
  return { ...core, DndContext: ({ children, onDragEnd }: Props) => (
    <>
      {children}
      <button onClick={() => onDragEnd({ active: { id: 'cls' }, over: { id: 'rss' } })}>模拟拖动</button>
    </>
  ) }
})

function mount(enabled = true) {
  const changed = vi.fn()
  const notify = vi.fn()
  const sources = [{ ...source(), enabled }, { ...source('rss', '订阅'), builtin: false }]
  render(<SourceDrawer open sources={sources} onClose={vi.fn()} onChanged={changed} notify={notify} />)
  return { changed, notify, user: userEvent.setup() }
}

it.each([true, false])('启用状态为 %s 时同步切换采集和显示', async enabled => {
  const { user, changed } = mount(enabled)
  await user.click(screen.getByRole('switch', { name: /财联社/ }))
  expect(api.patch).toHaveBeenCalledWith({ key: 'cls', enabled: !enabled, visible: !enabled })
  expect(changed).toHaveBeenCalledOnce()
})

it('配置更新失败保留原状态并提示', async () => {
  api.patch.mockRejectedValueOnce(new Error('未保存'))
  const { user, changed, notify } = mount()
  await user.click(screen.getByRole('switch', { name: /财联社/ }))
  expect(notify).toHaveBeenCalledWith('未保存')
  expect(changed).not.toHaveBeenCalled()
})

it('移动后按新顺序提交全部源键', async () => {
  const { user, changed } = mount()
  await user.click(screen.getByText('模拟拖动'))
  expect(api.reorder).toHaveBeenCalledWith({ keys: ['rss', 'cls'] })
  await waitFor(() => expect(changed).toHaveBeenCalledOnce())
})

it('内置源不显示删除，取消确认不会删除订阅', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(false)
  const { user } = mount()
  expect(screen.queryByTitle('删除 财联社')).toBeNull()
  await user.click(screen.getByTitle('删除 订阅'))
  expect(api.remove).not.toHaveBeenCalled()
})

it('拖动后先显示新顺序，保存失败恢复原顺序', async () => {
  let reject = () => {}
  api.reorder.mockImplementationOnce(() => new Promise((_, fail) => {
    reject = () => fail(new Error('保存失败'))
  }))
  const { user, notify } = mount()
  const order = () => screen.getAllByRole('switch').map(el => el.getAttribute('aria-label'))
  await user.click(screen.getByText('模拟拖动'))
  expect(order()).toEqual(['关闭 订阅', '关闭 财联社'])
  reject()
  await waitFor(() => expect(order()).toEqual(['关闭 财联社', '关闭 订阅']))
  expect(notify).toHaveBeenCalledOnce()
})
