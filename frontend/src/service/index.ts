/** 接口层统一出口。
 *
 * 一个业务域一个子目录：news（含源配置）、calendar。
 * 这里只做 re-export，调用方写 `from '@/service'` 即可。
 */
export * from './auth'
export * from './calendar'
export * from './news'
export * from './news/source'
