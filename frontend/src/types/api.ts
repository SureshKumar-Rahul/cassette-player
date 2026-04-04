// ─── Cassette AI — API Contract Types ───
// These interfaces mirror the backend's Pydantic schemas exactly.
// When the FastAPI server is built, these MUST stay in sync.

// ─── System ───

export interface SystemStatus {
  /** Current model status string, e.g. "Active", "Loading", "Error" */
  status: string
  /** GPU/hardware identifier reported by the backend */
  hardware: string
  /** Derived client-side from a successful fetch — not sent by server */
  isOnline: boolean
  /** True when no LLM provider is configured — triggers onboarding */
  needsSetup: boolean
  /** Active LLM provider name, null if not configured */
  provider: string | null
  /** Active model name, null if not configured */
  model: string | null
}

// ─── Memory / Tapes ───

export interface TapeModule {
  /** Unique tape identifier (slug) */
  id: string
  /** Human-readable tape name */
  name: string
  /** Short description or label, e.g. "ACTIVE_REEL_01" */
  description: string
  /** Whether the tape is currently loaded into the retrieval engine */
  isLoaded: boolean
}

export interface TapeToggleResponse {
  /** The tape ID that was toggled */
  id: string
  /** New loaded state after the toggle */
  isLoaded: boolean
}

// ─── Chat / RAG ───

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: string
  /** Tapes used as RAG context for this response (assistant messages only) */
  sourceTapes?: string[]
}

export interface AskRequest {
  /** The user's natural-language query */
  query: string
  /** Optional: restrict retrieval to specific tape IDs */
  tapeIds?: string[]
  /** Optional: prior conversation turns for context-aware rewriting */
  chatHistory?: Pick<ChatMessage, 'role' | 'content'>[]
  /** Search across all tapes regardless of toggle state */
  omniMode?: boolean
  /** Number of context chunks to retrieve */
  topK?: number
  /** Generate a hypothetical answer for better semantic retrieval */
  useHyde?: boolean
  /** Use Cross-Encoder re-ranking (false = fast vector-only mode) */
  useReranker?: boolean
  /** Maximum prompt token window */
  maxTokens?: number
}

export interface SearchConfig {
  omniMode: boolean
  topK: number
  useHyde: boolean
  useReranker: boolean
  maxTokens: number
  temperature: number
}

export interface AskResponse {
  /** The generated answer text */
  answer: string
  /** Tapes that contributed RAG context to this answer */
  sourceTapes: string[]
  /** Server-generated timestamp */
  timestamp: string
}

// ─── Providers ───

export interface ProviderInfo {
  name: string
  models: string[]
  hasKey: boolean
}

export interface ProviderList {
  activeProvider: string
  activeModel: string
  providers: ProviderInfo[]
}

// ─── Ingestion Status ───

export interface TapeStatus {
  status: 'pending' | 'ingesting' | 'ready' | 'failed'
  error?: string | null
}

// ─── Evaluation ───

export interface TapeEvaluation {
  status: 'pending' | 'running' | 'complete' | 'failed'
  faithfulness?: number | null
  answerRelevancy?: number | null
  contextPrecision?: number | null
  error?: string | null
}

// ─── Error ───

export interface ApiError {
  /** Machine-readable error code */
  code: string
  /** Human-readable error message */
  message: string
}
