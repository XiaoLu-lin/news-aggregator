import { useState } from 'react'
import { Badge } from '@/components'
import { cn } from '@/lib/utils'
import { ConceptSkeleton } from '../TabSkeleton'

interface Props {
  data: Stock.ConceptData
  loading: boolean
}

/** 概念匹配：必须包含的板块 chip + 300 行同概念个股表。 */
export function ConceptTable({ data, loading }: Props) {
  // 默认全不选：全选等于没筛选，用户点哪个才追加哪个条件
  const [required, setRequired] = useState<Set<string>>(new Set())
  const [source, setSource] = useState('同花顺概念')

  const toggle = (name: string): void => {
    setRequired((prev) => {
      const next = new Set(prev)
      if (next.has(name)) next.delete(name)
      else next.add(name)
      return next
    })
  }

  const rows = data.items.filter((item) => {
    if (required.size === 0) return true
    const plates = item.plate.split(',').map((p) => p.trim())
    return [...required].every((name) => plates.includes(name))
  })

  // 后端从腾讯行情取的 float_mv 已是「亿元」单位，不要再除 1e8
  const fmtNum = (n: number | null): string =>
    n == null ? '--' : `${n.toFixed(2)}亿`

  return (
    <div className="flex min-h-0 flex-1 flex-col px-4 pt-3">
      <div className="mb-2.5 flex shrink-0 flex-wrap items-center gap-1.5">
        <select
          value={source}
          onChange={(event) => setSource(event.target.value)}
          aria-label="概念来源"
          className="h-6 rounded-[4px] border border-border bg-card px-1.5 text-[11px] text-text-2 outline-none focus:ring-1 focus:ring-ring/40"
          title="当前使用同花顺概念口径"
        >
          <option value="同花顺概念">同花顺概念</option>
        </select>
        <span className="text-[11px] text-text-2">必须包含：</span>
        {data.concepts.map((name) => (
          <Badge
            key={name}
            asChild
            variant="outline"
            className={cn(
              'cursor-pointer select-none border text-foreground transition-colors',
              // 未选中：正常边框；hover：主题色描边+主题色字；选中：实心主题色
              'hover:border-destructive hover:text-destructive',
              required.has(name) &&
                'border-destructive bg-destructive text-destructive-foreground hover:text-destructive-foreground',
            )}
          >
            <button
              type="button"
              aria-pressed={required.has(name)}
              onClick={() => toggle(name)}
            >
              {name}
            </button>
          </Badge>
        ))}
      </div>

      {loading ? (
        <ConceptSkeleton chips={Math.min(data.concepts.length || 6, 8)} />
      ) : (
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain pb-6 [scrollbar-width:thin]">
          <table className="w-full border-collapse text-[11px]">
            <thead className="sticky top-0 bg-background">
              <tr className="text-text-2">
                <th className="border-b border-border py-1.5 text-left font-medium">名称</th>
                <th className="border-b border-border py-1.5 text-left font-medium">代码</th>
                <th className="border-b border-border py-1.5 text-right font-medium">涨幅</th>
                <th className="border-b border-border py-1.5 text-right font-medium">流通市值</th>
                <th className="border-b border-border py-1.5 text-center font-medium">匹配</th>
                <th className="border-b border-border py-1.5 text-left font-medium">相同概念</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((item) => (
                <tr key={item.code} className="hover:bg-hover">
                  <td className="border-b border-border py-1 whitespace-nowrap">{item.name}</td>
                  <td className="border-b border-border py-1 tabular-nums text-foreground">{item.code}</td>
                  <td
                    className={cn(
                      'border-b border-border py-1 text-right tabular-nums',
                      (item.change ?? 0) >= 0 ? 'text-destructive' : 'text-[#1a9c6b]',
                    )}
                  >
                    {item.change == null ? '--' : `${item.change.toFixed(2)}%`}
                  </td>
                  <td className="border-b border-border py-1 text-right tabular-nums">
                    {fmtNum(item.float_mv)}
                  </td>
                  <td className="border-b border-border py-1 text-center tabular-nums">
                    {item.count}
                  </td>
                  <td className="max-w-[180px] truncate border-b border-border py-1 text-foreground">
                    {item.plate.replaceAll(',', '，')}
                  </td>
                </tr>
              ))}
              {rows.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-xs text-text-3">
                    暂无数据
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
