export function formatDate(value, detailed = false) {
  if (!value) return '时间未知'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '时间未知'
  return new Intl.DateTimeFormat(
    'zh-CN',
    detailed
      ? { year: 'numeric', month: 'long', day: 'numeric', hour: '2-digit', minute: '2-digit' }
      : { month: 'long', day: 'numeric' },
  ).format(date)
}
export function formatNumber(value) {
  return typeof value === 'number' ? value.toLocaleString('zh-CN') : '—'
}
export function hostname(value) {
  try {
    return new URL(value).hostname.replace(/^www\./, '')
  } catch {
    return ''
  }
}
export function errorMessage(error, fallback = '请确认后端服务已启动，再试一次。') {
  if ([401, 403].includes(error.response?.status))
    return '访问被拒绝，请到设置页配置 API 访问令牌。'
  const detail = error.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}
