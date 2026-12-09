/** 通用格式化工具。与业务无关，放这里；数据源相关的见 lib/source.ts。 */

const pad = (n: number): string => String(n).padStart(2, '0')

/** 时间：当天只显示时分秒，跨天带月日。 */
export function fmtTime(ts: number): string {
  if (!ts) return '--:--:--'
  const d = new Date(ts * 1000)
  const hm = `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
  const sameDay = d.toDateString() === new Date().toDateString()
  return sameDay ? hm : `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${hm}`
}

/** 阅读数：过万折算成「1.2万」。 */
export function fmtNum(n: number): string {
  if (!n) return '0'
  if (n >= 10000) return `${(n / 10000).toFixed(n >= 100000 ? 0 : 1)}万`
  return String(n)
}
