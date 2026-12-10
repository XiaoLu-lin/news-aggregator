interface Props {
  detail: Stock.StockDetail
}

/** 简介区：公司亮点 / 主营业务 / 概念排名 / 申万行业 / 对标公司。 */
export function StockProfile({ detail }: Props) {
  const rows: { label: string; value: string }[] = [
    { label: '公司亮点', value: detail.base_describe },
    { label: '主营业务', value: detail.base_business },
    { label: '概念排名', value: detail.gn.join('|') },
    { label: '申万行业', value: detail.industry.join('|') },
    {
      label: '对标公司',
      value: detail.compare_list.map((item) => item.name).join('、'),
    },
  ]

  return (
    <div className="px-3 py-2.5">
      <h3 className="mb-2 border-l-[3px] border-destructive pl-2 text-[13px] font-semibold">
        简介
      </h3>
      <dl className="text-[12px] leading-[1.7]">
        {rows.map((row) => (
          <div key={row.label} className="flex gap-3 border-b border-border py-1.5 last:border-b-0">
            <dt className="w-[60px] shrink-0 text-text-2">{row.label}</dt>
            <dd className="min-w-0 flex-1 text-foreground">{row.value || '--'}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}
