import { createContext, useContext, useEffect, useState } from 'react'

export const PreferenceScope = createContext('guest')

/** 仅保存本标签页的展示偏好，按账号隔离。 */
export function usePreference<T>(name: string, initial: T) {
  const key = 'news:' + useContext(PreferenceScope) + ':' + name
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = sessionStorage.getItem(key)
      if (raw === null) return initial
      const saved = JSON.parse(raw)
      if (Array.isArray(initial)) {
        return Array.isArray(saved) && saved.every(item => typeof item === 'string') ? saved : initial
      }
      return typeof saved === typeof initial ? saved : initial
    } catch {
      return initial
    }
  })
  useEffect(() => {
    try {
      sessionStorage.setItem(key, JSON.stringify(value))
    } catch {
      // 无持久化权限时仍保留本次页面内的选择。
    }
  }, [key, value])
  return [value, setValue] as const
}
