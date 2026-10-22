import { useEffect, useRef, useState } from 'react'
import { api, rawUrl } from './api'

const IMAGE = ['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg']
const TEXT = ['txt', 'md', 'csv', 'json']
const OFFICE = ['docx', 'pptx', 'xlsx', 'doc', 'ppt', 'xls'] // Browser kann sie nicht anzeigen: gelesener Text je Seite

type Page = { page: number | null; text: string }

/** Docling liefert Markdown: Überschriften fett statt „# …“, Escapes wie „\\_“ entfernen. */
const readable = (text: string) =>
  text.split('\n').map((line, i) => {
    const clean = line.replace(/\\([_*#[\]])/g, '$1')
    const heading = clean.match(/^#+\s+(.*)/)
    return (
      <span key={i}>
        {heading ? <strong>{heading[1]}</strong> : clean}
        {'\n'}
      </span>
    )
  })

export function Viewer({ file, page, onClose }: { file: { id: number; name: string }; page?: number | null; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
  const [text, setText] = useState<string | null>(null)
  const [pages, setPages] = useState<Page[] | string | null>(null) // string = Meldung, warum es keine Ansicht gibt

  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal() // StrictMode ruft Effekte doppelt auf
  }, [])
  useEffect(() => {
    if (TEXT.includes(ext)) fetch(rawUrl(file.id)).then((r) => r.text()).then(setText)
    if (OFFICE.includes(ext)) api<Page[]>(`/files/${file.id}/pages`).then(setPages).catch((e) => setPages(e.message))
  }, [file.id, ext])
  useEffect(() => {
    if (Array.isArray(pages) && page) document.getElementById(`seite-${page}`)?.scrollIntoView({ block: 'start' })
  }, [pages, page])

  const download = (
    <a href={rawUrl(file.id, true)} className="text-blue-700 underline">
      Datei herunterladen
    </a>
  )
  let body
  if (ext === 'pdf') {
    // Eigener pdf.js-Viewer statt Browser-Viewer: springt auch in Safari zur richtigen Seite
    const src = `/pdfjs/web/viewer.html?file=${encodeURIComponent(rawUrl(file.id))}#page=${page ?? 1}`
    body = <iframe title={file.name} src={src} className="h-full w-full" />
  } else if (IMAGE.includes(ext)) {
    body = <img src={rawUrl(file.id)} alt={file.name} className="m-auto max-h-full max-w-full object-contain" />
  } else if (TEXT.includes(ext)) {
    body = <pre className="h-full w-full overflow-auto whitespace-pre-wrap p-6 font-sans leading-relaxed">{text ?? 'Lädt …'}</pre>
  } else if (ext === 'html' || ext === 'htm') {
    body = <iframe title={file.name} sandbox="" src={rawUrl(file.id)} className="h-full w-full bg-white" />
  } else if (OFFICE.includes(ext)) {
    const unit = ext.startsWith('ppt') ? 'Folie' : ext.startsWith('xls') ? 'Blatt' : 'Seite'
    body =
      typeof pages === 'string' || pages === null ? (
        <p className="m-auto p-6 text-center text-gray-600">
          {pages ?? 'Lädt …'}
          <br />
          {download}
        </p>
      ) : (
        <div className="h-full w-full overflow-auto p-6">
          <p className="mb-4 text-sm text-gray-500">Gelesener Text der Datei. Das Original zeigt {download}.</p>
          {pages.map((p) => (
            <section
              key={p.page ?? 0}
              id={`seite-${p.page}`}
              className={`mb-6 rounded-lg bg-white p-5 shadow-sm ${p.page !== null && p.page === page ? 'ring-2 ring-blue-400' : ''}`}
            >
              {p.page !== null && (
                <h3 className="mb-2 text-sm font-semibold text-gray-500">
                  {unit} {p.page}
                </h3>
              )}
              <pre className="whitespace-pre-wrap font-sans leading-relaxed">{readable(p.text)}</pre>
            </section>
          ))}
        </div>
      )
  } else {
    body = (
      <p className="m-auto p-6 text-center text-gray-600">
        Für diesen Dateityp gibt es keine Vorschau.
        <br />
        {download}
      </p>
    )
  }

  return (
    <dialog
      ref={ref}
      onCancel={onClose}
      aria-label={file.name}
      className="m-auto h-[92vh] w-[92vw] max-w-none overflow-hidden rounded-xl p-0 shadow-2xl backdrop:bg-black/40"
    >
      <div className="flex h-full flex-col">
        <header className="flex items-center gap-3 border-b border-gray-200 px-4 py-2">
          <h2 className="flex-1 truncate font-medium">
            {file.name}
            {page ? <span className="text-gray-500"> · {ext.startsWith('ppt') ? 'Folie' : 'Seite'} {page}</span> : null}
          </h2>
          <a href={rawUrl(file.id, true)} className="rounded-md px-3 py-1.5 hover:bg-gray-100">
            Herunterladen
          </a>
          <button onClick={onClose} className="rounded-md px-3 py-1.5 hover:bg-gray-100">
            Schließen
          </button>
        </header>
        <div className="flex min-h-0 flex-1 bg-gray-50">{body}</div>
      </div>
    </dialog>
  )
}
