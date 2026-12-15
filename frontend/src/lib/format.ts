export type Tone = 'gray' | 'green' | 'red' | 'amber' | 'blue' | 'violet'

export const fmtDate = (s: string | null) => (s ? new Date(s).toLocaleString() : '—')
export function fmtBytes(n: number) {
  if (n < 1024) return `${n} B`
  return n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`
}
export function statusTone(status: string): Tone {
  if (['indexed', 'completed', 'supported', 'approved'].includes(status)) return 'green'
  if (['failed', 'refuted', 'rejected'].includes(status)) return 'red'
  if (['queued', 'parsing', 'indexing', 'running', 'inconclusive'].includes(status)) return 'amber'
  return 'gray'
}
export const riskTone = (risk: string): Tone => (risk === 'high' ? 'red' : risk === 'medium' ? 'amber' : 'green')
export const confidenceTone = (c: string): Tone => (c === 'high' ? 'green' : c === 'medium' ? 'amber' : 'red')
export function modalityLabel(m: unknown): string | null {
  return m === 'vision' ? 'AI description' : m === 'ocr' || m === 'image_ocr' ? 'OCR' : null
}
