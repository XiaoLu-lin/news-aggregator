import axios, {
  type AxiosError,
  type AxiosInstance,
  type AxiosPromise,
  type AxiosRequestConfig,
  type AxiosResponse,
  type InternalAxiosRequestConfig,
  type Method,
} from 'axios'

/**
 * 相同请求的处理策略：
 * - cancel：取消前一个相同请求，发送新的（默认，适合搜索防抖）
 * - return：直接返回前一个请求的 Promise，不重复发送
 */
type CacheRequestFn = 'cancel' | 'return'

export interface ApiFetchConfig extends AxiosRequestConfig {
  /** 请求前处理（可修改 config 并返回） */
  beforeRequest?: (nowConfig: ApiFetchConfig, initConfig: ApiFetchConfig) => unknown
  /** 请求发送错误处理 */
  requestError?: (
    err: AxiosError,
    retryFn: (config: AxiosRequestConfig) => AxiosPromise<unknown>,
    initConfig: ApiFetchConfig,
  ) => unknown
  /** 响应后处理（可修改响应并返回） */
  beforeResponse?: (
    response: AxiosResponse,
    nowConfig: ApiFetchConfig,
    reqConfig: ApiFetchConfig,
  ) => unknown
  /** 响应错误处理 */
  responseError?: (
    err: AxiosError,
    retryFn: (config: AxiosRequestConfig) => AxiosPromise<unknown>,
    initConfig: ApiFetchConfig,
  ) => unknown
  recoveryFor?: (url: string) => (<T>(retry: () => Promise<T>) => Promise<T>) | undefined
  /** 是否启用请求去重 */
  cacheRequest?: boolean
  /** 重复请求处理策略，默认 cancel */
  cacheRequestFn?: CacheRequestFn
}

interface ApiFetchSetConfig extends AxiosRequestConfig {
  otherOptions?: Record<string, unknown>
  requestSetKey?: string
}

interface RequestContent {
  /** POST/PUT/PATCH 请求体 */
  data?: unknown
  /** GET query string 参数 */
  query?: unknown
  /** FormData 表单（自动转换） */
  formdata?: Record<string, unknown>
}

interface RequestOptions {
  [key: string | number | symbol]: unknown
  /** 原始 axios 配置（会 merge 进请求 config） */
  originOptions?: Omit<
    AxiosRequestConfig,
    'url' | 'method' | 'baseURL' | 'params' | 'data' | 'signal'
  >
}

export interface RequestCacheContent<T> extends AxiosPromise<T> {
  cancel?: (reason?: string) => void
}

/** js 对象转 FormData */
function objToFormData(obj: Record<string, unknown>): FormData {
  const formData = new FormData()
  Object.keys(obj).forEach((key) => {
    const value = obj[key]
    if (Array.isArray(value)) {
      value.forEach((item) => formData.append(key, String(item)))
    } else if (value !== undefined && value !== null) {
      formData.append(key, String(value))
    }
  })
  return formData
}

/** 生成请求唯一 key（用于去重），对参数键排序保证稳定性 */
function buildUniqueKey(
  url: string,
  method: Method,
  params: unknown = {},
  data: unknown = {},
): string {
  const serialize = (obj: unknown): string => {
    if (obj instanceof FormData) {
      const tmp: Record<string, string> = {}
      obj.forEach((v, k) => {
        tmp[k] = String(v)
      })
      return JSON.stringify(tmp)
    }
    if (obj && typeof obj === 'object') {
      return JSON.stringify(
        Object.keys(obj)
          .sort()
          .reduce<Record<string, unknown>>((acc, k) => {
            acc[k] = (obj as Record<string, unknown>)[k]
            return acc
          }, {}),
      )
    }
    return JSON.stringify(obj)
  }
  return `${url}?${serialize(params)}&${serialize(data)}&${method}`
}

/** 构建 axios 请求配置 */
function buildConfig(
  method: Method,
  url: string,
  content?: RequestContent,
  options?: RequestOptions,
): ApiFetchSetConfig {
  const config: ApiFetchSetConfig = {
    method: method.toUpperCase() as Method,
    url,
    params: (content?.query as AxiosRequestConfig['params']) ?? {},
    data: content?.formdata
      ? objToFormData(content.formdata)
      : (content?.data as AxiosRequestConfig['data']) ?? {},
  }

  if (options) {
    const { originOptions, ...rest } = options
    if (rest && typeof rest === 'object') config.otherOptions = rest
    if (originOptions && typeof originOptions === 'object') {
      Object.assign(config, originOptions)
    }
  }
  return config
}

/**
 * Fetch — 统一 HTTP 客户端。
 *
 * 特性：
 * - 请求去重：同 URL+Method+参数 的请求自动取消前一个
 * - 统一拦截器：beforeRequest / beforeResponse / responseError
 * - 支持 GET / POST / PUT / PATCH / DELETE / FormData
 *
 * 相比 skill 原版用 axios.CancelToken（1.x 已废弃），这里改用 AbortController，
 * 对外 cancel() 接口保持一致。
 */
export class Fetch {
  private config: ApiFetchConfig
  private instance: AxiosInstance
  private cache = new Map<string, RequestCacheContent<unknown>>()

  constructor(config: ApiFetchConfig) {
    this.config = config
    this.instance = axios.create(config)
    this.initInterceptors()
  }

  get<T>(url: string, content?: RequestContent, options?: RequestOptions): RequestCacheContent<T> {
    return this.send(this.instance, buildConfig('GET', url, content, options))
  }

  post<T>(url: string, content?: RequestContent, options?: RequestOptions): RequestCacheContent<T> {
    return this.send(this.instance, buildConfig('POST', url, content, options))
  }

  put<T>(url: string, content?: RequestContent, options?: RequestOptions): RequestCacheContent<T> {
    return this.send(this.instance, buildConfig('PUT', url, content, options))
  }

  patch<T>(url: string, content?: RequestContent, options?: RequestOptions): RequestCacheContent<T> {
    return this.send(this.instance, buildConfig('PATCH', url, content, options))
  }

  delete<T>(url: string, content?: RequestContent, options?: RequestOptions): RequestCacheContent<T> {
    return this.send(this.instance, buildConfig('DELETE', url, content, options))
  }

  /** 取消所有待处理请求 */
  cancelAll(): void {
    this.cache.forEach((p) => p.cancel?.('cancelAll'))
    this.cache.clear()
  }

  private initInterceptors(): void {
    this.instance.interceptors.request.use(
      (config) => {
        if (this.config.beforeRequest) {
          return (
            (this.config.beforeRequest(config as ApiFetchConfig, this.config) as InternalAxiosRequestConfig) ??
            config
          )
        }
        return config
      },
      (error) => {
        if (this.config.requestError) {
          return (
            this.config.requestError(
              error,
              (c) => this.send(this.instance, c as ApiFetchSetConfig),
              this.config,
            ) ?? Promise.reject(error)
          )
        }
        return Promise.reject(error)
      },
    )

    this.instance.interceptors.response.use(
      (response) => {
        if (this.config.beforeResponse) {
          return (
            this.config.beforeResponse(
              response,
              this.config,
              response.config as ApiFetchConfig,
            ) ?? response
          )
        }
        return response.data
      },
      (error) => {
        if (this.config.responseError) {
          return (
            this.config.responseError(
              error,
              (c) => this.send(this.instance, c as ApiFetchSetConfig),
              this.config,
            ) ?? Promise.reject(error)
          )
        }
        return Promise.reject(error)
      },
    )
  }

  private send<T>(factory: AxiosInstance, config: ApiFetchSetConfig): RequestCacheContent<T> {
    const cacheEnabled = config.otherOptions?.cacheRequest ?? this.config.cacheRequest
    const strategy: CacheRequestFn =
      (config.otherOptions?.cacheRequestFn as CacheRequestFn) ??
      this.config.cacheRequestFn ??
      'cancel'
    const key = buildUniqueKey(config.url!, config.method as Method, config.params, config.data)

    const existing = this.cache.get(key)
    if (cacheEnabled && existing) {
      if (strategy === 'cancel') {
        existing.cancel?.(`duplicate request cancelled: ${config.url}`)
      } else {
        return existing as RequestCacheContent<T>
      }
    }

    const controller = new AbortController()
    config.signal = controller.signal
    config.requestSetKey = key

    const recover = this.config.recoveryFor?.(config.url ?? '')
    // 用原始配置重发一次，保留取消信号，避免重试被自身去重或重复序列化请求体。
    const sendOnce = () => factory<T>(config)
    const promise: RequestCacheContent<T> = sendOnce().catch((error: unknown) => {
      if (recover && axios.isAxiosError(error) && error.response?.status === 401 && !controller.signal.aborted) {
        return recover(sendOnce)
      }
      throw error
    }).finally(() => {
      // 已取消的旧请求可能晚于新请求入缓存，只能清理自己的条目。
      if (this.cache.get(key) === promise) this.cache.delete(key)
    })

    promise.cancel = (reason?: string) => controller.abort(reason)
    this.cache.set(key, promise as RequestCacheContent<unknown>)
    return promise
  }
}
