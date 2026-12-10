import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components'
import { CATEGORY_COLORS } from '../BreadthChart'

interface Props {
  data: EtfBreadth.Result
}

/** 各类别当日累计成交额明细：与图表共用配色，按最新值降序。 */
export function CategoryTable({ data }: Props) {
  const names = Object.keys(data.series)
  const colorOf = (name: string): string =>
    CATEGORY_COLORS[names.indexOf(name) % CATEGORY_COLORS.length]

  const rows = names
    .map((name) => {
      const values = data.series[name] ?? []
      const latest = values[values.length - 1] ?? 0
      return {
        name,
        color: colorOf(name),
        latest,
        count: data.category_counts?.[name] ?? 0,
      }
    })
    .sort((a, b) => b.latest - a.latest)

  const total = rows.reduce((sum, r) => sum + r.latest, 0)

  return (
    <div className="mt-4">
      <h3 className="mb-2 border-l-[3px] border-destructive pl-2 text-[13px] font-semibold">
        分类明细
      </h3>
      <Table>
        <TableHeader>
          <TableRow className="border-b border-border">
            <TableHead>类别</TableHead>
            <TableHead className="text-right">ETF 数量</TableHead>
            <TableHead className="text-right">累计成交额（亿）</TableHead>
            <TableHead className="text-right">占比</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => (
            <TableRow key={r.name}>
              <TableCell>
                <span className="flex items-center gap-1.5">
                  <span className="size-2 rounded-full" style={{ backgroundColor: r.color }} />
                  {r.name}
                </span>
              </TableCell>
              <TableCell className="text-right tabular-nums text-text-2">{r.count}</TableCell>
              <TableCell className="text-right font-medium tabular-nums text-destructive">
                {r.latest.toFixed(2)}
              </TableCell>
              <TableCell className="text-right tabular-nums text-text-2">
                {total > 0 ? `${((r.latest / total) * 100).toFixed(1)}%` : '--'}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
