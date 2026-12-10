import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { StockDrawer } from '../StockDrawer'

interface DrawerState {
  open: (code: string, name: string) => void
}

const DrawerContext = createContext<DrawerState | null>(null)

/** 子组件调 open(code, name) 打开股票详情抽屉。 */
export function useStockDrawer(): DrawerState {
  const ctx = useContext(DrawerContext)
  if (!ctx) throw new Error('useStockDrawer 必须在 StockDrawerProvider 内使用')
  return ctx
}

/** 页面级单例抽屉 + Context，避免每个股票卡各挂一个 Sheet。 */
export function StockDrawerProvider({ children }: { children: ReactNode }) {
  const [code, setCode] = useState<string | null>(null)
  const [name, setName] = useState('')

  const open = useCallback((nextCode: string, nextName: string): void => {
    setCode(nextCode)
    setName(nextName)
  }, [])
  const value = useMemo(() => ({ open }), [open])

  return (
    <DrawerContext.Provider value={value}>
      {children}
      <StockDrawer code={code} name={name} onClose={() => setCode(null)} />
    </DrawerContext.Provider>
  )
}
