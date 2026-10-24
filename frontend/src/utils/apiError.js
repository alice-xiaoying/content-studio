// 把 axios / fetch 的异常翻译成"诚实"的中文提示。
// 过去这些地方一律写死「后端未运行」，但很多失败其实和后端是否在跑无关
// （代理没转发 /api、CORS、4xx/5xx、超时、代码抛错……），一律说"后端没启动"
// 会误导排查——用户明明后端开着却看到"未运行"。这里按真实情况分类。
export function describeApiError(e, action = '操作') {
  if (!e) return `${action}失败`
  // axios 网络层错误：连不上 / 被 CORS 拦 / 请求中断
  if (e.code === 'ERR_NETWORK' || e.message === 'Network Error' || e.code === 'ECONNABORTED') {
    return `${action}失败：无法连接后端（网络错误，请确认后端已启动且前端 /api 代理指向了正确端口）`
  }
  // 有请求但完全没收到响应（代理把 /api 转到了一个没起服务的端口也会走这里）
  if (e.request && !e.response) {
    return `${action}失败：请求未收到响应（很可能是 /api 代理指向了未运行的端口）`
  }
  const status = e.response && e.response.status
  if (status) {
    const data = e.response.data || {}
    const detail =
      (typeof data === 'object' ? data.detail || data.message : '') || ''
    const tail = detail ? `（${String(detail).slice(0, 120)}）` : ''
    return `${action}失败：服务器返回 ${status}${tail}`
  }
  // 其它（代码抛错等）
  const msg = e.message ? String(e.message).slice(0, 160) : ''
  return `${action}失败：${msg || '未知错误'}`
}
