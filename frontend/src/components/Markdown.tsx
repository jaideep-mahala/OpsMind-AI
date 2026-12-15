import ReactMarkdown from 'react-markdown'

/** Turn [n] into a clickable citation, but never inside fenced code blocks. */
function linkCitations(text: string, count: number): string {
  return text
    .split(/(```[\s\S]*?```)/g)
    .map((part, i) => i % 2 === 1 ? part : part.replace(/\[(\d{1,2})\](?!\()/g, (m, n: string) =>
      Number(n) >= 1 && Number(n) <= count ? `[${n}](#cite-${n})` : m))
    .join('')
}

export function Markdown({ text, sourceCount = 0, onCite }: { text: string; sourceCount?: number; onCite?: (n: number) => void }) {
  return (
    <div className="md text-sm leading-relaxed">
      <ReactMarkdown
        disallowedElements={['img']}
        unwrapDisallowed
        components={{
          a: ({ href, children }) => {
            if (href?.startsWith('#cite-')) {
              const n = Number(href.slice(6))
              return (
                <button type="button" onClick={() => onCite?.(n)}
                  className="mx-0.5 rounded bg-indigo-100 px-1 text-xs font-semibold text-indigo-700 no-underline hover:bg-indigo-200 dark:bg-indigo-900 dark:text-indigo-200">
                  [{children}]
                </button>
              )
            }
            return <a href={href} target="_blank" rel="noopener noreferrer nofollow">{children}</a>
          },
        }}
      >
        {linkCitations(text, sourceCount)}
      </ReactMarkdown>
    </div>
  )
}
