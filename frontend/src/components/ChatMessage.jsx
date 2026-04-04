import { lazy, Suspense } from 'react'
import { motion } from 'framer-motion'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeSanitize, { defaultSchema } from 'rehype-sanitize'

// Allow standard markdown HTML while blocking scripts and event handlers
const sanitizeSchema = {
  ...defaultSchema,
  attributes: {
    ...defaultSchema.attributes,
    code: [...(defaultSchema.attributes?.code || []), 'className'],
    span: [...(defaultSchema.attributes?.span || []), 'className', 'style'],
  },
}

const CodeBlock = lazy(() => import('./CodeBlock'))

// ─── Markdown component overrides ───

const markdownComponents = {
  code({ inline, className, children, ...props }) {
    const match = /language-(\w+)/.exec(className || '')
    const lang = match ? match[1] : ''

    if (!inline && (match || String(children).includes('\n'))) {
      return (
        <Suspense
          fallback={
            <pre className="my-3 p-4 rounded-xl bg-surface-container-lowest border border-white/5 text-xs text-on-surface/60 overflow-x-auto">
              <code>{children}</code>
            </pre>
          }
        >
          <CodeBlock language={lang}>{String(children).replace(/\n$/, '')}</CodeBlock>
        </Suspense>
      )
    }

    return (
      <code
        className="px-1.5 py-0.5 rounded-md bg-primary/10 text-primary text-[0.8em] font-mono border border-primary/10"
        {...props}
      >
        {children}
      </code>
    )
  },
  p({ children }) {
    return <p className="mb-3 last:mb-0 leading-relaxed">{children}</p>
  },
  h1({ children }) {
    return <h1 className="text-lg font-headline font-bold text-primary mb-3 mt-4 first:mt-0">{children}</h1>
  },
  h2({ children }) {
    return <h2 className="text-base font-headline font-bold text-primary/80 mb-2 mt-3 first:mt-0">{children}</h2>
  },
  h3({ children }) {
    return <h3 className="text-sm font-headline font-bold text-on-surface mb-2 mt-3 first:mt-0">{children}</h3>
  },
  ul({ children }) {
    return <ul className="list-disc list-inside mb-3 space-y-1 text-on-surface/80">{children}</ul>
  },
  ol({ children }) {
    return <ol className="list-decimal list-inside mb-3 space-y-1 text-on-surface/80">{children}</ol>
  },
  li({ children }) {
    return <li className="leading-relaxed">{children}</li>
  },
  blockquote({ children }) {
    return (
      <blockquote className="border-l-2 border-secondary/40 pl-4 my-3 text-on-surface-variant/70 italic">
        {children}
      </blockquote>
    )
  },
  a({ href, children }) {
    return (
      <a href={href} target="_blank" rel="noopener noreferrer" className="text-primary underline underline-offset-2 hover:text-primary-dim transition-colors">
        {children}
      </a>
    )
  },
  table({ children }) {
    return (
      <div className="overflow-x-auto my-3">
        <table className="w-full text-sm border-collapse">{children}</table>
      </div>
    )
  },
  thead({ children }) {
    return <thead className="border-b border-white/10 text-left">{children}</thead>
  },
  th({ children }) {
    return <th className="px-3 py-2 font-headline text-[10px] uppercase tracking-widest text-on-surface-variant/60">{children}</th>
  },
  td({ children }) {
    return <td className="px-3 py-2 border-b border-white/5 text-on-surface/70">{children}</td>
  },
  hr() {
    return <hr className="border-white/5 my-4" />
  },
  strong({ children }) {
    return <strong className="font-bold text-on-surface">{children}</strong>
  },
  em({ children }) {
    return <em className="italic text-on-surface/80">{children}</em>
  },
}

// ─── Component ───

export default function ChatMessage({ role, content, timestamp, sourceTapes }) {
  const isAI = role === 'assistant'
  const label = isAI ? 'CASSETTE_OS_v1.0' : 'ADMIN_INPUT'

  if (role === 'thinking') {
    return (
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex flex-col items-start max-w-[90%] md:max-w-2xl gap-2"
      >
        <div className="flex items-center gap-2 px-1">
          <span className="text-[10px] font-headline text-secondary tracking-tighter">
            CASSETTE_OS_v1.0
          </span>
        </div>
        <div className="bg-onyx border-l-2 border-secondary/30 p-4 md:p-6 rounded-r-xl flex items-center gap-3 shadow-[0_0_10px_rgba(255,0,255,0.05)]">
          <div className="flex gap-1">
            <div className="w-1.5 h-1.5 bg-secondary rounded-full animate-bounce [animation-delay:-0.3s]" />
            <div className="w-1.5 h-1.5 bg-secondary rounded-full animate-bounce [animation-delay:-0.15s]" />
            <div className="w-1.5 h-1.5 bg-secondary rounded-full animate-bounce" />
          </div>
          <span className="text-xs italic text-on-surface-variant/80">
            synthesizing...
          </span>
        </div>
      </motion.div>
    )
  }

  return (
    <motion.div
      initial={{ opacity: 0, x: isAI ? -20 : 20 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ duration: 0.4, ease: 'easeOut' }}
      className={`flex flex-col gap-2 max-w-[90%] md:max-w-2xl ${
        isAI ? 'self-start items-start' : 'self-end items-end'
      }`}
    >
      <div className="flex items-center gap-2 px-1">
        <span
          className={`text-[10px] font-headline tracking-tighter uppercase ${
            isAI ? 'text-secondary' : 'text-on-surface-variant/60'
          }`}
        >
          {label} <span className="opacity-40 ml-1">{timestamp}</span>
        </span>
      </div>
      <div
        className={`p-4 md:p-6 transition-all duration-300 ease-in-out ${
          isAI
            ? 'bg-onyx border-l-2 border-secondary shadow-[inset_0_0_20px_rgba(255,0,255,0.05)] rounded-r-xl'
            : 'bg-charcoal border-r-2 border-white/10 rounded-l-xl text-right'
        }`}
      >
        {isAI ? (
          <div className="text-sm text-on-surface/90">
            <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[[rehypeSanitize, sanitizeSchema]]} components={markdownComponents}>
              {content}
            </ReactMarkdown>
          </div>
        ) : (
          <p className="text-sm leading-relaxed text-on-surface/90">{content}</p>
        )}
      </div>

      {isAI && sourceTapes?.length > 0 && (
        <div className="flex items-center gap-1.5 px-1">
          <span className="text-[9px] font-headline text-on-surface-variant/40 uppercase tracking-wider">
            src:
          </span>
          {sourceTapes.map((tape) => (
            <span
              key={tape}
              className="text-[9px] font-headline text-primary/60 bg-primary/5 px-1.5 py-0.5 rounded-sm uppercase tracking-wider"
            >
              {tape}
            </span>
          ))}
        </div>
      )}
    </motion.div>
  )
}
