export type Role = 'viewer' | 'engineer' | 'admin'
export const ROLE_ORDER: Record<Role, number> = { viewer: 0, engineer: 1, admin: 2 }

export interface User { id: string; email: string; role: Role; org_id: string; org_name: string; is_active: boolean }
export interface TokenResponse { access_token: string; token_type: string; expires_in: number; user: User }

export interface DocumentOut {
  id: string; filename: string; doc_type: string; content_type: string; size_bytes: number; sha256: string
  version: number; status: string; error: string | null; page_count: number | null; char_count: number | null
  chunk_strategy: string | null; chunk_count: number | null; embedding_model: string | null
  parse_info: Record<string, unknown>; created_at: string
}
export interface ChunkOut {
  id: string; chunk_index: number; parent_id: string | null; is_parent: boolean; heading: string | null
  page: number | null; char_count: number; text: string; meta: Record<string, unknown>
}

export interface Source {
  n: number; chunk_id: string; document_id: string; filename: string; doc_type: string; heading: string | null
  page: number | null; score: number; snippet: string; cited: boolean
  modality?: string | null; dense_score?: number | null; rerank_score?: number | null
}
export interface ChatResponse {
  query_id: string; answer: string; abstained: boolean; abstain_reason: string | null; sources: Source[]
  warnings: string[]; model: string | null; prompt_version: string; retrieval_ms: number; generation_ms: number
}
export interface HistoryItem { id: string; question: string; abstained: boolean; created_at: string; feedback: number | null }

export interface RetrievedEvidence {
  n: number; chunk_id: string; document_id: string; filename: string; doc_type: string; heading: string | null
  page: number | null; score: number; matched_text: string; context: string; parent_id: string | null
  meta: Record<string, unknown>; dense_score: number | null; sparse_score: number | null; rerank_score: number | null
}

export interface EvidenceItem {
  id: string; tool: string; query: string; chunk_id: string; document_id: string; filename: string
  doc_type: string; heading: string | null; text: string; score: number; meta: Record<string, unknown>
}
export interface Hypothesis {
  id: string; statement: string; status: string; confidence: string
  supporting: string[]; contradicting: string[]; reasoning: string
}
export interface ActionItem { index: number; description: string; risk: 'low' | 'medium' | 'high'; evidence_ids: string[]; requires_approval: boolean }
export interface Report {
  summary: string; undetermined: boolean
  root_cause: { statement: string | null; evidence_ids: string[]; confidence: string }
  contributing_factors: string[]; recommended_actions: ActionItem[]; open_questions: string[]
  hypotheses: Hypothesis[]; evidence: Record<string, EvidenceItem>; warnings: string[]
  stop_reason: string; needs_human_review: boolean
}
export interface TraceEvent {
  node: string; t?: number; tool?: string; query?: string; found?: string[]; hypothesis?: string | null
  hypotheses?: { id: string; statement: string }[]
  results?: { id: string; status: string; supporting: string[] }[]
  warnings?: string[]
}
export interface Decision { action_index: number; decision: string; decided_by: string; note: string | null; created_at: string }
export interface Alert { title: string; description?: string; service?: string | null; severity?: string | null; time_from?: string | null; time_to?: string | null }
export interface Investigation {
  id: string; status: string; alert: Alert; hypotheses: Hypothesis[]; trace: TraceEvent[]; report: Report | null
  metrics: Record<string, number>; error: string | null; model: string | null; prompt_version: string | null
  created_at: string; started_at: string | null; completed_at: string | null; decisions: Decision[]
}
export interface AuditEntry {
  id: string; user_email: string | null; action: string; resource_type: string | null
  resource_id: string | null; ip: string | null; detail: Record<string, unknown>; created_at: string
}
