const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')

let unauthorizedHandler = null

export class ApiError extends Error {
  constructor(message, { status = 0, retryAfter = null } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.retryAfter = retryAfter
  }
}

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler
}

function messageFromDetail(detail) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg || 'Invalid request').join('. ')
  }
  return 'The request could not be completed.'
}

async function request(path, { token, ...options } = {}) {
  const headers = new Headers(options.headers || {})
  if (options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  if (token) headers.set('Authorization', `Bearer ${token}`)

  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers })
  } catch {
    throw new ApiError('Could not reach the TTS server. Check that the backend is running.')
  }

  if (response.status === 401 && unauthorizedHandler) unauthorizedHandler()
  if (!response.ok) {
    let payload = {}
    try {
      payload = await response.json()
    } catch {
      // Some upstream failures do not return a JSON body.
    }
    const retryAfter = response.headers.get('Retry-After')
    let message = messageFromDetail(payload.detail)
    if (response.status === 429 && retryAfter) {
      message += ` Try again in ${retryAfter} seconds.`
    }
    throw new ApiError(message, { status: response.status, retryAfter })
  }

  if (response.status === 204 || response.headers.get('content-length') === '0') return null
  const contentType = response.headers.get('content-type') || ''
  if (!contentType.includes('application/json')) return response
  return response.json()
}

export const api = {
  health: () => request('/api/health'),
  register: (email, password) =>
    request('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  login: (email, password) =>
    request('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  getMe: (token) => request('/api/auth/me', { token }),
  getVoices: (token, language) => {
    const query = language ? `?language=${encodeURIComponent(language)}` : ''
    return request(`/api/voices${query}`, { token })
  },
  createGeneration: (token, payload) =>
    request('/api/tts', {
      method: 'POST',
      token,
      body: JSON.stringify(payload),
    }),
  listGenerations: (token, favoritesOnly = false) =>
    request(`/api/generations?limit=50&offset=0&favorites_only=${favoritesOnly}`, { token }),
  toggleFavorite: (token, id, isFavorite) =>
    request(`/api/generations/${id}/favorite`, {
      method: 'PATCH',
      token,
      body: JSON.stringify({ is_favorite: isFavorite }),
    }),
  deleteGeneration: (token, id) =>
    request(`/api/generations/${id}`, { method: 'DELETE', token }),
  fetchGenerationAudioBlob: async (token, id) => {
    const response = await request(`/api/generations/${id}/audio`, { token })
    return response.blob()
  },
}
