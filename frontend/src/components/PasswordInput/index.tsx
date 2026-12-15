import { useState, type ComponentProps } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { Button, Input } from '@/components'
import { cn } from '@/lib/utils'

export function PasswordInput({ className, ...props }: ComponentProps<typeof Input>) {
  const [visible, setVisible] = useState(false)
  const Icon = visible ? EyeOff : Eye
  return (
    <div className="relative">
      <Input {...props} type={visible ? 'text' : 'password'} className={cn(className, 'pr-10')} />
      <Button type="button" variant="ghost" size="icon"
        className="absolute top-1/2 right-1 -translate-y-1/2 text-text-2"
        aria-label={(visible ? '隐藏' : '显示') + props['aria-label']}
        onClick={() => setVisible(!visible)}>
        <Icon className="size-4" aria-hidden="true" />
      </Button>
    </div>
  )
}
