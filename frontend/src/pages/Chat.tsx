import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Markdown } from '../components/Markdown'
import { SourceCard } from '../components/SourceCard'
import { Badge, Button, ErrorBox, PageHeader, Spinner, cx } from '../components/ui'
import { api } from '../lib/api'
import { streamSse } from '../lib/sse'
import type { ChatResponse, HistoryItem, Source } from '../lib/types'

interface Message {
  id: string
  role: 'user' | 'assistant'
  text: string
  streaming?: boolean
  response?: ChatResponse
  sources?: Source[]
  error?: string
}

const DOC_TYPES = ['runbook', 'incident_report', 'architecture_doc', 'code', 'log', 'screenshot', 'diagram']
const WARNING_TEXT: Record<string, string> = {
  high_risk_command: 'Mentions a destructive command: review before running',
  markdown_image_removed: 'An image link was removed from the answer',
  possible_prompt_leak: 'Answer may expose internal instructions',
  answer_has_no_valid_citations: 'No valid citations',
}
const describeWarning = (w: string) =>
  w.startsWith('unknown_url') ? 'Contains links not found in your sources'
  : w.startsWith('invalid_citation') ? 'Cites a source that does not exist'
  : WARNING_TEXT[w] ?? w

let seq = 0
const uid = () => `${Date.now()}-${seq++}`

export default function Chat() {
  const queryClient = useQueryClient()
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [types, setTypes] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [activeId, setActiveId] = useState<string | null>(null)
  const [activeCite, setActiveCite] = useState<number | null>(null)
  const [rated, setRated] = useState<Record<string, number>>({})
  const abortRef = useRef<AbortController | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  const history = useQuery({ queryKey: ['history'], queryFn: () => api<HistoryItem[]>('/chat/history?limit=6') })
  const feedback = useMutation({
    mutationFn: ({ id, rating }: { id: string; rating: 1 | -1 }) => api(`/chat/${id}/feedback`, { method: 'POST', json: { rating } }),
  })

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages])

  async function send(question: string) {
    const q = question.trim()
    if (!q || busy) return
    const botId = uid()
    setMessages((m) => [...m, { id: uid(), role: 'user', text: q }, { id: botId, role: 'assistant', text: '', streaming: true }])
    setInput('')
    setBusy(true)
    setActiveId(botId)
    setActiveCite(null)
    const controller = new AbortController()
    abortRef.current = controller
    const patch = (fn: (m: Message) => Message) => setMessages((ms) => ms.map((m) => (m.id === botId ? fn(m) : m)))

    try {
      await streamSse('/chat/stream', { question: q, doc_types: types.length ? types : null }, (e) => {
        if (e.event === 'sources') patch((m) => ({ ...m, sources: (e.data as { sources: Source[] }).sources }))
        else if (e.event === 'token') patch((m) => ({ ...m, text: m.text + (e.data as { text: string }).text }))
        else if (e.event === 'done') {
          const r = e.data as ChatResponse
          patch((m) => ({ ...m, text: r.answer, response: r, sources: r.sources, streaming: false }))
        } else if (e.event === 'error') patch((m) => ({ ...m, error: (e.data as { detail: string }).detail }))
      }, controller.signal)
    } catch (err) {
      if ((err as Error).name !== 'AbortError') patch((m) => ({ ...m, error: err instanceof Error ? err.message : 'Request failed' }))
    } finally {
      patch((m) => ({ ...m, streaming: false }))
      setBusy(false)
      queryClient.invalidateQueries({ queryKey: ['history'] })
    }
  }

  const active = messages.find((m) => m.id === activeId)

  return (
    <div className="flex h-[calc(100vh-3rem)] flex-col">
      <PageHeader title="Ask OpsMind" subtitle="Answers are grounded in your documents and cite their sources." />
      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[1fr_380px]">
        <div className="flex min-h-0 flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto pr-1">
            {messages.length === 0 && (
              <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500 dark:border-slate-700">
                Try: “Why is the payment service returning 503 errors and what should I check first?”
              </div>
            )}
            {messages.map((m) => m.role === 'user' ? (
              <div key={m.id} className="ml-auto max-w-[85%] rounded-xl bg-indigo-600 px-4 py-2 text-sm text-white">{m.text}</div>
            ) : (
              <div key={m.id} onClick={() => setActiveId(m.id)}
                className={cx('rounded-xl border bg-white p-4 dark:bg-slate-900', activeId === m.id ? 'border-indigo-300 dark:border-indigo-700' : 'border-slate-200 dark:border-slate-700')}>
                {m.error && <ErrorBox error={m.error} />}
                {m.streaming && !m.response ? (
                  <p className="whitespace-pre-wrap text-sm">{m.text || <span className="inline-flex items-center gap-2 text-slate-500"><Spinner /> Searching your knowledge base…</span>}</p>
                ) : m.response?.abstained ? (
                  <div className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
                    {m.text}<div className="mt-1 text-xs opacity-70">reason: {m.response.abstain_reason}</div>
                  </div>
                ) : m.text ? (
                  <Markdown text={m.text} sourceCount={m.sources?.length ?? 0} onCite={(n) => { setActiveId(m.id); setActiveCite(n) }} />
                ) : null}
                {m.response && (
                  <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-2 text-xs text-slate-500 dark:border-slate-800">
                    {m.response.warnings.map((w) => <Badge key={w} tone="amber">{describeWarning(w)}</Badge>)}
                    <span>{m.response.model} · retrieval {m.response.retrieval_ms} ms · generation {(m.response.generation_ms / 1000).toFixed(1)} s</span>
                    <span className="ml-auto flex gap-1">
                      {([1, -1] as const).map((r) => (
                        <button key={r} type="button" disabled={!!rated[m.response!.query_id]}
                          onClick={() => { setRated({ ...rated, [m.response!.query_id]: r }); feedback.mutate({ id: m.response!.query_id, rating: r }) }}
                          className={cx('rounded px-2 py-1 hover:bg-slate-100 dark:hover:bg-slate-800', rated[m.response!.query_id] === r && 'bg-indigo-100 dark:bg-indigo-900')}>
                          {r === 1 ? '👍' : '👎'}
                        </button>
                      ))}
                    </span>
                  </div>
                )}
              </div>
            ))}
            <div ref={bottomRef} />
          </div>

          <div className="mt-3 space-y-2">
            <div className="flex flex-wrap gap-1">
              {DOC_TYPES.map((t) => (
                <button key={t} type="button" onClick={() => setTypes((cur) => cur.includes(t) ? cur.filter((x) => x !== t) : [...cur, t])}
                  className={cx('rounded-full border px-2.5 py-0.5 text-xs', types.includes(t) ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300' : 'border-slate-300 text-slate-500 dark:border-slate-700')}>
                  {t}
                </button>
              ))}
              {types.length === 0 && <span className="text-xs text-slate-400">searching all document types</span>}
            </div>
            <div className="flex gap-2">
              <textarea rows={2} value={input} onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(input) } }}
                placeholder="Ask about an incident… (Enter to send, Shift+Enter for a new line)"
                className="flex-1 resize-none rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-500 dark:border-slate-600 dark:bg-slate-800" />
              {busy ? <Button variant="secondary" onClick={() => abortRef.current?.abort()}>Stop</Button>
                    : <Button onClick={() => send(input)} disabled={!input.trim()}>Send</Button>}
            </div>
            {history.data && history.data.length > 0 && (
              <div className="flex flex-wrap items-center gap-1 text-xs text-slate-500">
                Recent:
                {history.data.map((h) => (
                  <button key={h.id} type="button" onClick={() => setInput(h.question)} title={h.question}
                    className="max-w-[14rem] truncate rounded bg-slate-100 px-2 py-0.5 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700">{h.question}</button>
                ))}
              </div>
            )}
          </div>
        </div>

        <aside className="min-h-0 overflow-y-auto rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-700 dark:bg-slate-900">
          <h2 className="mb-2 text-sm font-semibold">Sources {active?.sources ? `(${active.sources.length})` : ''}</h2>
          {!active?.sources?.length && <p className="text-xs text-slate-500">Evidence used for the selected answer appears here.</p>}
          <div className="space-y-2">{active?.sources?.map((s) => <SourceCard key={s.chunk_id} s={s} active={activeCite === s.n} />)}</div>
        </aside>
      </div>
    </div>
  )
}
