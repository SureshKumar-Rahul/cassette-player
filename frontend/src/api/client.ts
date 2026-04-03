import axios from 'axios'
import type { AxiosInstance, InternalAxiosRequestConfig, AxiosResponse } from 'axios'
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

// ─── Axios Instance ───

const client: AxiosInstance = axios.create({
  baseURL: '/api',
  timeout: 30_000,
  headers: { 'Content-Type': 'application/json' },
})

// ─── Mock Layer ───
// Intercepts all /api/* requests and returns typed fake data.
// Remove this interceptor (or set USE_MOCKS=false) once the FastAPI server is live.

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
  handle: (config: InternalAxiosRequestConfig) => Promise<unknown>
}

const mockRoutes: MockRoute[] = [
  // GET /api/status
  {
    match: (method, url) => method === 'get' && url === '/status',
    handle: async () => {
      await delay(randomDelay())
      return { status: 'Active', hardware: 'RTX 4090' }
    },
  },

  // GET /api/tapes
  {
    match: (method, url) => method === 'get' && url === '/tapes',
    handle: async () => {
      await delay(randomDelay())
      return MOCK_TAPES.map((t) => ({
        ...t,
        isLoaded: mockTapeState.get(t.id) ?? t.isLoaded,
      }))
    },
  },

  // POST /api/tapes/:name/toggle
  {
    match: (method, url) => method === 'post' && /^\/tapes\/[^/]+\/toggle$/.test(url),
    handle: async (config) => {
      await delay(randomDelay())
      const tapeId = config.url!.split('/')[2]
      const current = mockTapeState.get(tapeId)
      if (current === undefined) {
        throw { response: { status: 404, data: { code: 'TAPE_NOT_FOUND', message: `Tape "${tapeId}" not found` } } }
      }
      const newState = !current
      mockTapeState.set(tapeId, newState)
      return { id: tapeId, isLoaded: newState } as TapeToggleResponse
    },
  },

  // POST /api/ask
  {
    match: (method, url) => method === 'post' && url === '/ask',
    handle: async (config) => {
      await delay(800 + Math.random() * 1200) // 800–2000ms for "inference"
      const body: AskRequest = typeof config.data === 'string' ? JSON.parse(config.data) : config.data
      const query = body.query || ''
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

if (USE_MOCKS) {
  // Request interceptor: match mock routes and short-circuit with an adapter
  client.interceptors.request.use(async (config: InternalAxiosRequestConfig) => {
    const method = (config.method || 'get').toLowerCase()
    const url = config.url || ''

    for (const route of mockRoutes) {
      if (route.match(method, url)) {
        // Hijack the adapter to return mock data without hitting the network
        config.adapter = async () => {
          const data = await route.handle(config)
          return {
            data,
            status: 200,
            statusText: 'OK',
            headers: {},
            config,
          } as AxiosResponse
        }
        return config
      }
    }

    return config
  })
}

// ─── Typed API Functions ───

export async function fetchStatus(): Promise<SystemStatus> {
  const { data } = await client.get<Omit<SystemStatus, 'isOnline'>>('/status')
  return { ...data, isOnline: true }
}

export async function fetchTapes(): Promise<TapeModule[]> {
  const { data } = await client.get<TapeModule[]>('/tapes')
  return data
}

export async function toggleTape(tapeId: string): Promise<TapeToggleResponse> {
  const { data } = await client.post<TapeToggleResponse>(`/tapes/${tapeId}/toggle`)
  return data
}

export async function fetchTapeStatus(tapeId: string): Promise<TapeStatus> {
  const { data } = await client.get<TapeStatus>(`/tapes/${tapeId}/status`)
  return data
}

export async function fetchProviders(): Promise<ProviderList> {
  const { data } = await client.get<ProviderList>('/providers')
  return data
}

export async function switchProvider(provider: string, model?: string): Promise<{ provider: string; model: string }> {
  const { data } = await client.post('/providers', { provider, model })
  return data
}

export async function uploadToTape(tapeName: string, files: File[]): Promise<void> {
  const form = new FormData()
  files.forEach((f) => form.append('files', f))
  await client.post(`/tapes/${tapeName}/upload`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export async function triggerEvaluation(tapeId: string): Promise<void> {
  await client.post(`/tapes/${tapeId}/evaluate`)
}

export async function fetchEvaluation(tapeId: string): Promise<TapeEvaluation> {
  const { data } = await client.get<TapeEvaluation>(`/tapes/${tapeId}/evaluation`)
  return data
}

export async function askQuestion(request: AskRequest): Promise<AskResponse> {
  const { data } = await client.post<AskResponse>('/ask', request)
  return data
}

export default client
