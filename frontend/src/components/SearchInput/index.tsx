import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'

interface Props {
  value: string
  onChange: (value: string) => void
  placeholder?: string
  ariaLabel?: string
  className?: string
}

/**
 * 带放大镜与清除按钮的搜索输入框。
 *
 * 边框与 focus 态由外层容器负责（Input 自身无边框），
 * 这样图标、输入、清除按钮共享同一个胶囊外框。
 */
export function SearchInput({
  value,
  onChange,
  placeholder = '搜索',
  ariaLabel = '搜索',
  className,
}: Props) {
  return (
    <div
      className={cn(
        'flex h-[30px] w-full shrink-0 items-center gap-1.5 rounded-full border border-border',
        'bg-background px-2.5 text-text-3 transition-colors focus-within:border-[#b9c6d6]',
        className,
      )}
    >
      <svg width="13" height="13" viewBox="0 0 13 13" aria-hidden="true" className="shrink-0">
        <circle cx="5.5" cy="5.5" r="4" fill="none" stroke="currentColor" strokeWidth="1.4" />
        <path
          d="M8.6 8.6 L11.4 11.4"
          stroke="currentColor"
          strokeWidth="1.4"
          strokeLinecap="round"
        />
      </svg>

      <Input
        value={value}
        onChange={(ev) => onChange(ev.target.value)}
        placeholder={placeholder}
        spellCheck={false}
        aria-label={ariaLabel}
      />

      {value && (
        <Button
          variant="ghost"
          size="none"
          className="size-4 shrink-0 p-0 text-[11px] leading-none text-text-3 hover:text-foreground"
          onClick={() => onChange('')}
          aria-label="清除"
        >
          ✕
        </Button>
      )}
    </div>
  )
}
