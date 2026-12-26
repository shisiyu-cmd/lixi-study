import katex from 'katex'
import 'katex/contrib/mhchem'
import { useMemo } from 'react'

interface MathTextProps {
  text: string
  className?: string
}

function escapeHtml(raw: string): string {
  return raw.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}

function humanizePlainMath(raw: string): string {
  return raw
    .replace(/(\d+(?:\/\d+)?)\s*\*\s*sqrt\(([^()]+)\)/g, '$1√$2')
    .replace(/sqrt\(([^()]+)\)/g, '√$1')
}

function renderPlainSegment(raw: string): string {
  const escaped = escapeHtml(humanizePlainMath(raw))
  return escaped.replace(/\*\*([^*\n]+?)\*\*/g, '<strong>$1</strong>')
}

/**
 * Renders Chinese prose interleaved with inline $...$ or display $$...$$ LaTeX formulas via KaTeX.
 * Tokenizes BEFORE HTML-escaping so inequalities (<, >) and alignment (&) inside LaTeX parse cleanly.
 */
export function MathText({ text, className = '' }: MathTextProps) {
  const html = useMemo(() => {
    if (!text) return ''
    const regex = /(\$\$[\s\S]+?\$\$|\$[^$\n]+?\$)/g
    let out = ''
    let lastIndex = 0
    let match: RegExpExecArray | null

    while ((match = regex.exec(text)) !== null) {
      if (match.index > lastIndex) {
        out += renderPlainSegment(text.slice(lastIndex, match.index))
      }
      const token = match[0]
      const isDisplay = token.startsWith('$$')
      const expr = isDisplay ? token.slice(2, -2).trim() : token.slice(1, -1).trim()
      try {
        out += katex.renderToString(expr, { displayMode: isDisplay, throwOnError: false })
      } catch {
        out += escapeHtml(token)
      }
      lastIndex = regex.lastIndex
    }

    if (lastIndex < text.length) {
      out += renderPlainSegment(text.slice(lastIndex))
    }
    return out
  }, [text])

  return <span className={className} dangerouslySetInnerHTML={{ __html: html }} />
}
