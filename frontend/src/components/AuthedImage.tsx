import { useEffect, useState } from 'react'
import { apiFetch } from '../lib/api'

/** <img src> can't send an Authorization header, so fetch the bytes and show a blob URL. */
export function AuthedImage({ documentId, alt, className }: { documentId: string; alt: string; className?: string }) {
  const [url, setUrl] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    let objectUrl: string | null = null
    apiFetch(`/knowledge/documents/${documentId}/raw`)
      .then(async (res) => {
        if (!res.ok) throw new Error('failed')
        const blob = await res.blob()
        if (cancelled) return
        objectUrl = URL.createObjectURL(blob)
        setUrl(objectUrl)
      })
      .catch(() => setFailed(true))
    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [documentId])

  if (failed) return <div className="text-xs text-slate-500">Image unavailable</div>
  if (!url) return <div className="h-24 animate-pulse rounded bg-slate-200 dark:bg-slate-700" />
  return <img src={url} alt={alt} className={className} />
}
