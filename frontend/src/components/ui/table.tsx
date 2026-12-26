import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

/** 通用表格基础件（shadcn 结构）：表头/表体/行/单元格分离， sticky 表头由使用方控制。 */
function Table({ className, containerClassName, ...props }: ComponentProps<'table'> & {
  containerClassName?: string
}) {
  return (
    <div className={cn('relative w-full overflow-x-auto [scrollbar-width:thin]', containerClassName)}>
      <table
        data-slot="table"
        className={cn('w-full border-collapse text-[12px]', className)}
        {...props}
      />
    </div>
  )
}

function TableHeader({ className, ...props }: ComponentProps<'thead'>) {
  return <thead data-slot="table-header" className={className} {...props} />
}

function TableBody({ className, ...props }: ComponentProps<'tbody'>) {
  return <tbody data-slot="table-body" className={className} {...props} />
}

function TableRow({ className, ...props }: ComponentProps<'tr'>) {
  return (
    <tr
      data-slot="table-row"
      className={cn('border-b border-border last:border-b-0', className)}
      {...props}
    />
  )
}

function TableHead({ className, ...props }: ComponentProps<'th'>) {
  return (
    <th
      data-slot="table-head"
      className={cn('px-2 py-1.5 text-left text-[11px] font-medium whitespace-nowrap text-text-2', className)}
      {...props}
    />
  )
}

function TableCell({ className, ...props }: ComponentProps<'td'>) {
  return (
    <td
      data-slot="table-cell"
      className={cn('px-2 py-1.5', className)}
      {...props}
    />
  )
}

export { Table, TableHeader, TableBody, TableRow, TableHead, TableCell }
