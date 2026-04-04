import type {
  SystemStatus,
  TapeModule,
  TapeToggleResponse,
  TapeStatus,
  TapeEvaluation,
  ProviderList,
  AskRequest,
  AskResponse,
} from '../types/api'

// ─── Fetch Wrapper ───

const BASE_URL = '/api'
const DEFAULT_TIMEOUT = 30_000

class ApiError extends Error {
  status: number
  statusText: string
  body: unknown

  constructor(status: number, statusText: string, body: unknown) {
    super(`API error ${status}: ${statusText}`)
    this.name = 'ApiError'
    this.status = status
    this.statusText = statusText
    this.body = body
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), DEFAULT_TIMEOUT)

  try {
    const response = await fetch(`${BASE_URL}${path}`, {
      ...options,
      signal: controller.signal,
    })

    if (!response.ok) {
      let body: unknown
      try {
        body = await response.json()
      } catch {
        body = await response.text()
      }
      throw new ApiError(response.status, response.statusText, body)
    }

    // 204 No Content or empty body
    const text = await response.text()
    if (!text) return undefined as T

    return JSON.parse(text) as T
  } finally {
    clearTimeout(timeoutId)
  }
}

function get<T>(path: string): Promise<T> {
  return request<T>(path)
}

function post<T>(path: string, body?: unknown): Promise<T> {
  // FormData: let the browser set Content-Type with the correct boundary
  if (body instanceof FormData) {
    return request<T>(path, {
      method: 'POST',
      body,
    })
  }

  return request<T>(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
}

function del<T>(path: string): Promise<T> {
  return request<T>(path, { method: 'DELETE' })
}

// ─── Mock Layer ───
// Intercepts all /api/* requests and returns typed fake data.
// Set USE_MOCKS=true to enable during development without a backend.

const USE_MOCKS = false

const MOCK_TAPES: TapeModule[] = [
  { id: 'studio', name: 'Studio', description: 'ACTIVE_REEL_01', isLoaded: true },
  { id: 'archive', name: 'Archive', description: 'COLLECTION_V2', isLoaded: false },
  { id: 'sequencer', name: 'Sequencer', description: 'PATTERN_FLOW', isLoaded: false },
  { id: 'library', name: 'Library', description: 'SYSTEM_LOGS', isLoaded: false },
]

// Track tape state across mock calls so toggles persist within a session
const mockTapeState = new Map<string, boolean>(
  MOCK_TAPES.map((t) => [t.id, t.isLoaded]),
)

function randomDelay(): number {
  return 500 + Math.random() * 1000 // 500–1500ms
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

interface MockRoute {
  match: (method: string, url: string) => boolean
  handle: (method: string, url: string, body?: unknown) => Promise<unknown>
}

const mockRoutes: MockRoute[] = [
  // GET /status
  {
    match: (method, url) => method === 'GET' && url === '/status',
    handle: async () => {
      await delay(randomDelay())
      return { status: 'Active', hardware: 'RTX 4090' }
    },
  },

  // GET /tapes
  {
    match: (method, url) => method === 'GET' && url === '/tapes',
    handle: async () => {
      await delay(randomDelay())
      return MOCK_TAPES.map((t) => ({
        ...t,
        isLoaded: mockTapeState.get(t.id) ?? t.isLoaded,
      }))
    },
  },

  // POST /tapes/:name/toggle
  {
    match: (method, url) => method === 'POST' && /^\/tapes\/[^/]+\/toggle$/.test(url),
    handle: async (_method, url) => {
      await delay(randomDelay())
      const tapeId = url.split('/')[2]
      const current = mockTapeState.get(tapeId)
      if (current === undefined) {
        throw new ApiError(404, 'Not Found', { code: 'TAPE_NOT_FOUND', message: `Tape "${tapeId}" not found` })
      }
      const newState = !current
      mockTapeState.set(tapeId, newState)
      return { id: tapeId, isLoaded: newState } as TapeToggleResponse
    },
  },

  // POST /ask
  {
    match: (method, url) => method === 'POST' && url === '/ask',
    handle: async (_method, _url, body) => {
      await delay(800 + Math.random() * 1200) // 800–2000ms for "inference"
      const request = body as AskRequest
      const query = request?.query || ''
      const loadedTapes = [...mockTapeState.entries()]
        .filter(([, loaded]) => loaded)
        .map(([id]) => id)

      const now = new Date()
      const ts = `${now.getHours()}:${String(now.getMinutes()).padStart(2, '0')}:${String(now.getSeconds()).padStart(2, '0')}`

      return {
        answer: `Directive received. Synthesizing "${query.split(' ').slice(0, 4).join(' ')}" module. Applying tape saturation algorithm. Signal path initialized. Context retrieved from ${loadedTapes.length} active tape(s).`,
        sourceTapes: loadedTapes,
        timestamp: ts,
      } as AskResponse
    },
  },
]

// When mocks are enabled, override get/post to intercept matching routes
const _originalGet = get
const _originalPost = post

function mockGet<T>(path: string): Promise<T> {
  for (const route of mockRoutes) {
    if (route.match('GET', path)) {
      return route.handle('GET', path) as Promise<T>
    }
  }
  return _originalGet<T>(path)
}

function mockPost<T>(path: string, body?: unknown): Promise<T> {
  for (const route of mockRoutes) {
    if (route.match('POST', path)) {
      return route.handle('POST', path, body) as Promise<T>
    }
  }
  return _originalPost<T>(path, body)
}

const api = {
  get: USE_MOCKS ? mockGet : get,
  post: USE_MOCKS ? mockPost : post,
}

// ─── Typed API Functions ───

export async function fetchStatus(): Promise<SystemStatus> {
  const data = await api.get<Omit<SystemStatus, 'isOnline'>>('/status')
  return { ...data, isOnline: true, needsSetup: data.needsSetup ?? false }
}

export async function fetchTapes(): Promise<TapeModule[]> {
  return api.get<TapeModule[]>('/tapes')
}

export async function toggleTape(tapeId: string): Promise<TapeToggleResponse> {
  return api.post<TapeToggleResponse>(`/tapes/${tapeId}/toggle`)
}

export async function fetchTapeStatus(tapeId: string): Promise<TapeStatus> {
  return api.get<TapeStatus>(`/tapes/${tapeId}/status`)
}

export async function fetchProviders(): Promise<ProviderList> {
  return api.get<ProviderList>('/providers')
}

export async function switchProvider(provider: string, model?: string): Promise<{ provider: string; model: string }> {
  return api.post('/providers', { provider, model })
}

export async function uploadToTape(tapeName: string, files: File[]): Promise<void> {
  const form = new FormData()
  files.forEach((f) => form.append('files', f))
  // Use post() directly — FormData body triggers the no-Content-Type path,
  // letting the browser set the correct multipart boundary automatically.
  await post(`/tapes/${tapeName}/upload`, form)
}

export async function triggerEvaluation(tapeId: string): Promise<void> {
  await api.post(`/tapes/${tapeId}/evaluate`)
}

export async function fetchEvaluation(tapeId: string): Promise<TapeEvaluation> {
  return api.get<TapeEvaluation>(`/tapes/${tapeId}/evaluation`)
}

export async function askQuestion(request: AskRequest): Promise<AskResponse> {
  return api.post<AskResponse>('/ask', request)
}

export async function deleteTape(tapeId: string): Promise<void> {
  await del(`/tapes/${tapeId}`)
}

export async function reingestTape(tapeName: string, files: File[]): Promise<void> {
  const form = new FormData()
  files.forEach((f) => form.append('files', f))
  await post(`/tapes/${tapeName}/reingest`, form)
}
