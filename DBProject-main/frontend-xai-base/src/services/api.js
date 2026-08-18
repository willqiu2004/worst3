import axios from 'axios'

// 同一页面常会并发请求profile、任务和通知；Session失效时只广播一次过期事件。
var sessionExpiryHandling = false

var http = axios.create({
  baseURL: '/api',
  timeout: 70000,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json'
  }
})

// 功能：解包后端统一响应，成功时只把 data 交给页面。
http.interceptors.response.use(function (response) {
  var payload = response.data || {}
  if (payload.code === 1) {
    var responseUrl = response.config && response.config.url ? String(response.config.url) : ''
    // 重新登录成功后，允许未来新的Session过期事件再次触发。
    if (responseUrl.indexOf('/auth/login') !== -1) sessionExpiryHandling = false
    return payload.data
  }
  var error = new Error(payload.msg || '请求失败，请稍后重试')
  error.payload = payload
  return Promise.reject(error)
}, function (error) {
  // 功能：统一处理 HTTP/网络错误，并在受保护接口返回 401 时广播会话过期事件。
  var requestUrl = error.config && error.config.url ? String(error.config.url) : ''
  // 功能：判断当前错误是否来自本来就允许匿名调用的认证接口。
  var publicAuthRequest = [
    '/auth/login',
    '/auth/register',
    '/auth/doctor-credential/ocr',
    '/auth/forgot-password'
  ].some(function (path) { return requestUrl.indexOf(path) !== -1 })
  if (
    error.response &&
    error.response.status === 401 &&
    requestUrl.indexOf('/auth/change-password') === -1 &&
    !publicAuthRequest &&
    !sessionExpiryHandling
  ) {
    sessionExpiryHandling = true
    window.dispatchEvent(new Event('medbox-session-expired'))
  }
  var message = error.response && error.response.data && error.response.data.msg
  if (message) {
    error.message = message
  } else if (!error.message || error.message === 'Network Error') {
    error.message = '无法连接服务，请确认后端已启动'
  }
  return Promise.reject(error)
})

export function get (url, params) {
  // 功能：发送带查询参数的 GET 请求。
  return http.get(url, { params: params })
}

export function post (url, data) {
  // 功能：发送 JSON POST 请求，未传数据时使用空对象。
  return http.post(url, data || {})
}

export function put (url, data) {
  // 功能：发送 JSON PUT 请求，RAG 文档启停操作使用该方法。
  return http.put(url, data || {})
}

export function patch (url, data) {
  // 功能：发送 JSON PATCH 请求，用于局部更新资源。
  return http.patch(url, data || {})
}

export function del (url) {
  // 功能：发送 DELETE 请求，RAG 对话和知识文件删除使用该方法。
  return http.delete(url)
}

export function upload (url, formData) {
  // 功能：以 multipart/form-data 上传文件，并把超时放宽到五分钟。
  // RAG 知识文件上传可能包含 PDF/DOCX，并需要等待同步解析和向量化，
  // 因此使用 multipart/form-data 和比普通 JSON 请求更长的超时时间。
  return http.post(url, formData, {
    timeout: 300000,
    headers: { 'Content-Type': 'multipart/form-data' }
  })
}

export default http
