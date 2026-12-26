import { useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent } from 'react'
import { createPortal } from 'react-dom'
import { Check, ChevronDown } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from './button'

type SelectOption = { value: string; label: string }

type SelectProps = {
  id: string
  label: string
  options: SelectOption[]
  placeholder?: string
}

function Select({ value, onChange, ...props }: SelectProps & {
  value: string
  onChange: (value: string) => void
}) {
  return <SelectControl {...props} selected={[value]} onChoose={onChange} />
}

function MultiSelect({ value, onChange, ...props }: SelectProps & {
  value: string[]
  onChange: (value: string[]) => void
}) {
  return (
    <SelectControl {...props} multiple selected={value} onChoose={(key) => {
      onChange(value.includes(key) ? value.filter((item) => item !== key) : [...value, key])
    }} />
  )
}

function SelectControl({ id, label, options, selected, placeholder = '请选择', multiple, onChoose }: SelectProps & {
  selected: string[]
  multiple?: boolean
  onChoose: (value: string) => void
}) {
  const listId = useId()
  const container = useRef<HTMLDivElement>(null)
  const activeOption = useRef<HTMLDivElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const [dialogLayer, setDialogLayer] = useState<{ host: HTMLElement; style: CSSProperties } | null>(null)
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const selectedIndex = options.findIndex((option) => selected.includes(option.value))
  const display = options.filter((option) => selected.includes(option.value)).map((option) => option.label).join('、') || placeholder

  useEffect(() => {
    if (!open) return
    const closeOutside = (event: PointerEvent) => {
      if (event.target instanceof Node
        && !container.current?.contains(event.target)
        && !list.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', closeOutside)
    return () => document.removeEventListener('pointerdown', closeOutside)
  }, [open])

  useLayoutEffect(() => {
    const anchor = container.current
    const host = anchor?.closest<HTMLElement>('[data-slot="dialog-content"]')
    if (!open || !anchor || !host) return
    const position = () => {
      const trigger = anchor.getBoundingClientRect()
      const dialog = host.getBoundingClientRect()
      const below = window.innerHeight - trigger.bottom - 12
      const above = trigger.top - 12
      const opensAbove = below < 224 && above > below
      setDialogLayer({
        host,
        style: {
          left: trigger.left - dialog.left - host.clientLeft,
          width: trigger.width,
          maxHeight: Math.max(0, Math.min(224, opensAbove ? above : below)),
          ...(opensAbove
            ? { bottom: dialog.bottom - trigger.top - host.clientTop + 4 }
            : { top: trigger.bottom - dialog.top - host.clientTop + 4 }),
        },
      })
    }
    const closeOnScroll = (event: Event) => {
      if (event.target instanceof Node && list.current?.contains(event.target)) return
      setOpen(false)
    }
    position()
    window.addEventListener('resize', position)
    window.addEventListener('scroll', closeOnScroll, true)
    return () => {
      window.removeEventListener('resize', position)
      window.removeEventListener('scroll', closeOnScroll, true)
    }
  }, [open])

  useEffect(() => {
    if (open) activeOption.current?.scrollIntoView?.({ block: 'nearest' })
  }, [active, open])

  const openList = (fallback = 0) => {
    setActive(selectedIndex >= 0 ? selectedIndex : fallback)
    setOpen(true)
  }

  const choose = (index: number) => {
    const option = options[index]
    if (!option) return
    onChoose(option.value)
    if (!multiple) setOpen(false)
  }

  const handleKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    switch (event.key) {
      case 'ArrowDown':
      case 'ArrowUp': {
        event.preventDefault()
        if (!open) {
          openList(event.key === 'ArrowUp' ? options.length - 1 : 0)
          return
        }
        const step = event.key === 'ArrowDown' ? 1 : -1
        setActive((current) => Math.max(0, Math.min(options.length - 1, current + step)))
        return
      }
      case 'Home':
      case 'End':
        if (open) {
          event.preventDefault()
          setActive(event.key === 'Home' ? 0 : options.length - 1)
        }
        return
      case 'Enter':
      case ' ':
        event.preventDefault()
        if (open) choose(active)
        else openList()
        return
      case 'Escape':
        if (open) {
          event.preventDefault()
          event.stopPropagation()
          setOpen(false)
        }
        return
    }
  }

  const menu = (
    <div ref={list} id={listId} style={dialogLayer?.style} role="listbox" aria-label={label} aria-multiselectable={multiple}
      className={cn('absolute z-10 max-h-56 overflow-auto rounded-md border border-border bg-card p-1 shadow-md',
        !dialogLayer && 'inset-x-0 top-full mt-1')}
      onMouseDown={(event) => event.preventDefault()}>
      {options.length === 0 && <p role="presentation" className="px-2 py-1.5 text-sm text-text-2">暂无选项</p>}
      {options.map((option, index) => {
        const checked = selected.includes(option.value)
        return (
          <div key={option.value} id={`${listId}-${index}`} role="option" aria-selected={checked}
            ref={active === index ? activeOption : undefined}
            className={cn('flex cursor-pointer items-center justify-between gap-2 rounded px-2 py-1.5 text-sm',
              active === index && 'bg-muted')}
            onMouseEnter={() => setActive(index)} onClick={() => choose(index)}>
            <span className="min-w-0 break-words">{option.label}</span>
            {checked && <Check size={14} aria-hidden="true" className="shrink-0 text-primary" />}
          </div>
        )
      })}
    </div>
  )

  return (
    <div ref={container} className="relative min-w-0">
      <Button id={id} type="button" variant="outline" size="none" role="combobox"
        data-slot="select-trigger" aria-label={label} aria-haspopup="listbox"
        aria-expanded={open} aria-controls={open ? listId : undefined}
        aria-activedescendant={open && options[active] ? `${listId}-${active}` : undefined}
        title={display}
        className="h-9 w-full justify-between rounded-md px-3 text-sm font-normal text-foreground"
        onBlur={() => setOpen(false)}
        onKeyDown={handleKeyDown}
        onClick={() => { if (open) setOpen(false); else openList() }}>
        <span className="truncate">{display}</span>
        <ChevronDown size={16} aria-hidden="true" className={cn('shrink-0 text-text-2', open && 'rotate-180')} />
      </Button>
      {open && (dialogLayer ? createPortal(menu, dialogLayer.host) : menu)}
    </div>
  )
}

export { MultiSelect, Select }
