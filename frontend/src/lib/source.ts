/** 数据源的展示逻辑：品牌色与状态文案。
 *
 * 放 lib 而不是 utils：这是 sources 域的业务知识（怎么判断"抓取失败"、
 * 每个源用什么颜色），不是通用的格式化工具。
 */
import type { SourceInfo, SourceTone } from '@/types'

/** 各数据源的品牌色，用于抽屉里的状态圆点。自定义源回落到中性灰。 */
export const SOURCE_COLORS: Record<string, string> = {
  jin10: '#b8860b',
  cls: '#c0392b',
  eastmoney: '#dd7a33',
  sina: '#c9a227',
  ths: '#2f6fb5',
  wscn: '#7b4fa8',
  gelonghui: '#0f8f7d',
}

/** 源状态的中文标签与色调。 */
export function sourceStatus(source: SourceInfo): { label: string; tone: SourceTone } {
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
