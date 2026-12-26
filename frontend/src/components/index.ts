/**
 * 全站统一出口：跨页复用组件 + shadcn 基础件。
 *
 * 页面专属组件不在这里导出，它们各自归在 pages/<Page>/components/index.ts。
 * 这样使用方只需记住一个来源 '@/components'，同时不会把业务组件泄漏成全局 API。
 */
export { EmptyState } from './EmptyState'
export { ConfirmDialog } from './ConfirmDialog'

export * from './ui/accordion'
export * from './ui/alert-dialog'
export * from './ui/badge'
export * from './ui/button'
export * from './ui/card'
export * from './ui/chart-tooltip'
export * from './ui/input'
export * from './ui/navigation-menu'
export * from './ui/select'
export * from './ui/sheet'
export * from './ui/skeleton'
export * from './ui/sonner'
export * from './ui/switch'
export * from './ui/table'
export { PasswordInput } from './PasswordInput'
export * from './ui/dialog'
