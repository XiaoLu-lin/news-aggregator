import type { SourceInfo } from './types'

/** 各数据源的品牌色，用于抽屉里的状态圆点。自定义源回落到中性灰。 */
export const SOURCE_COLORS: Record<string, string> = {
  cls: '#c0392b',
  eastmoney: '#dd7a33',
  sina: '#c9a227',
  ths: '#2f6fb5',
  wscn: '#7b4fa8',
  gelonghui: '#0f8f7d',
}

const pad = (n: number): string => String(n).padStart(2, '0')

/** 时间：当天只显示时分秒，跨天带月日。 */
export function fmtTime(ts: number): string {
  if (!ts) return '--:--:--'
  const d = new Date(ts * 1000)
  const hm = `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
  const sameDay = d.toDateString() === new Date().toDateString()
  return sameDay ? hm : `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${hm}`
}

/** 相对时间：刚刚 / 3 分钟前 / 2 小时前。 */
export function fmtAgo(ts: number): string {
  if (!ts) return ''
  const diff = Math.floor(Date.now() / 1000) - ts
  if (diff < 60) return '刚刚'
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`
  return `${Math.floor(diff / 86400)} 天前`
}

/** 阅读数：过万折算成「1.2万」。 */
export function fmtNum(n: number): string {
  if (!n) return '0'
  if (n >= 10000) return `${(n / 10000).toFixed(n >= 100000 ? 0 : 1)}万`
  return String(n)
}

/** 源状态的中文标签与是否算「有问题」。 */
export function sourceStatus(source: SourceInfo): { label: string; tone: 'ok' | 'warn' | 'off' } {
  if (!source.enabled) return { label: '已停用', tone: 'off' }
  if (source.status === 'error') {
    // 偶发一两次失败只是网络抖动，重型退避后通常自己就恢复了，
    // 连续失败才值得标红，否则「抓取失败」会天天误报。
    return source.fail_count >= 3
      ? { label: '抓取失败', tone: 'warn' }
      : { label: '重试中', tone: 'off' }
  }
  if (source.status === 'ok') return { label: '正常', tone: 'ok' }
  return { label: '等待首轮', tone: 'off' }
}
