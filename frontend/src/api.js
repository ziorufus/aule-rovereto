export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

async function request(method, url, body, { timeout } = {}) {
  const opts = { method, credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } }
  // AbortSignal.timeout() non esiste sui browser più vecchi (es. Chromium di Anthias):
  // si usa AbortController + setTimeout, supportato ovunque.
  // Come AbortSignal.timeout(), il timer copre anche la lettura del corpo della risposta.
  if (timeout && typeof AbortController !== 'undefined') {
    const controller = new AbortController()
    setTimeout(() => controller.abort(), timeout)
    opts.signal = controller.signal
  }
  if (body instanceof FormData) opts.body = body
  else if (body !== undefined) {
    opts.body = JSON.stringify(body)
    opts.headers['Content-Type'] = 'application/json'
  }
  const res = await fetch(url, opts)
  if (!res.ok) {
    let msg = `Errore ${res.status}`
    try {
      const data = await res.json()
      if (typeof data.detail === 'string') msg = data.detail
      else if (Array.isArray(data.detail)) msg = data.detail.map((d) => d.msg).join('; ')
    } catch {
      /* risposta non JSON */
    }
    throw new ApiError(res.status, msg)
  }
  if (res.status === 204) return null
  const type = res.headers.get('content-type') || ''
  return type.includes('json') ? res.json() : res.text()
}

export const api = {
  get: (url, options) => request('GET', url, undefined, options),
  post: (url, body) => request('POST', url, body),
  put: (url, body) => request('PUT', url, body),
  patch: (url, body) => request('PATCH', url, body),
  del: (url) => request('DELETE', url),
}
