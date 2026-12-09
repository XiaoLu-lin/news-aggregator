import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

/**
 * 合并类名并消解 Tailwind 冲突。
 *
 * shadcn 组件的 variant 和调用方传进来的 className 经常撞车（比如两边都写了
 * bg-* / px-*），用模板字符串拼会让两个都生效、谁赢取决于 CSS 顺序；
 * twMerge 会保留最后一处，结果可预期。
 */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs))
}
