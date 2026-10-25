import { useCallback, useEffect, useState } from 'react'
import { api, send, type CardSource, type Term, type Tree } from './api'
import { CardEditor, fileOptions, useJobs } from './Cards'
import { useDialog } from './Dialog'
import { button } from './Files'
import { Rich } from './Markdown'

type Props = { tree: Tree; moduleId: number | null; openSource: (s: CardSource) => void }

export function Glossary({ tree, moduleId, openSource }: Props) {
  const [terms, setTerms] = useState<Term[]>([])
  const [filter, setFilter] = useState('')
  const [editing, setEditing] = useState<Term | 'new' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const { ask, dialog } = useDialog()

  const load = useCallback(async () => {
    const found = await api<Term[]>(`/glossary${moduleId === null ? '' : `?module_id=${moduleId}`}`)
    setTerms(found.sort((a, b) => a.term.localeCompare(b.term, 'de'))) // Ä bei A, nicht hinter Z wie in SQLite
  }, [moduleId])
  useEffect(() => {
    load().catch((e) => setError(e.message))
  }, [load])
  const jobs = useJobs('glossary', moduleId, load)

  async function collect() {
    const options = fileOptions(tree, moduleId)
    if (!options.length) return setError('Hier gibt es noch keine eingelesenen Dateien.')
    const file = await ask({
      title: 'Begriffe aus einer Datei sammeln',
      message: 'Félix trägt Fachbegriffe mit kurzer Erklärung ins Glossar ein. Das läuft im Hintergrund und kann auf älteren Laptops einige Minuten dauern.',
      options,
      confirm: 'Weiter',
    })
    if (!file) return
    const count = await ask({
      title: 'Wie viele Begriffe höchstens?',
      options: ['10', '20', '30'].map((n) => ({ value: n, label: `${n} Begriffe` })),
      confirm: 'Sammeln',
    })
    if (!count) return
    try {
      await send('POST', '/glossary/generate', { file_id: Number(file), count: Number(count) })
    } catch (e) {
      setError((e as Error).message)
    }
  }

  async function remove(term: Term) {
    setError(null)
    try {
      await send('DELETE', `/glossary/${term.id}`)
    } catch (e) {
      setError((e as Error).message)
    }
    await load()
  }

  const moduleName = tree.folders.find((f) => f.id === moduleId)?.name
  const needle = filter.trim().toLocaleLowerCase('de')
  const shown = terms.filter((t) => `${t.term} ${t.definition}`.toLocaleLowerCase('de').includes(needle))
  const running = jobs.filter((j) => j.status === 'waiting' || j.status === 'running')
  const failed = jobs.filter((j) => j.status === 'error')

  return (
    <div className="mx-auto max-w-3xl">
      <header className="mb-6 flex flex-wrap items-center gap-2">
        <h2 className="mr-auto text-2xl font-semibold">Glossar{moduleName ? ` – ${moduleName}` : ''}</h2>
        <button className={button} disabled={moduleId === null} title={moduleId === null ? 'Erst links ein Modul wählen' : undefined} onClick={() => setEditing('new')}>
          Neuer Begriff
        </button>
        <button className={button} onClick={collect}>
          Aus Datei sammeln
        </button>
      </header>
      {moduleId === null && <p className="mb-4 text-sm text-gray-600">Für einen neuen Begriff links ein Modul wählen. „Aus Datei sammeln“ geht auch über alle Module.</p>}

      {running.map((j) => (
        <p key={j.id} role="status" className="mb-3 rounded-md bg-blue-50 px-4 py-2 text-blue-800">
          Félix sammelt Begriffe aus „{j.file}“ … {j.status === 'waiting' ? '(wartet auf den vorigen Auftrag)' : ''}
        </p>
      ))}
      {failed.map((j) => (
        <p key={j.id} role="alert" className="mb-3 rounded-md border border-red-200 bg-red-50 px-4 py-2 text-red-800">
          Begriffe aus „{j.file}“ konnten nicht gesammelt werden: {j.error}
        </p>
      ))}
      {error && (
        <p role="alert" className="mb-3 rounded-md border border-red-200 bg-red-50 px-4 py-2 text-red-800">
          {error}
        </p>
      )}

      {terms.length > 0 && (
        <input
          type="search"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder={`${terms.length} Begriffe durchsuchen`}
          aria-label="Glossar durchsuchen"
          className="mb-4 w-full rounded-md border border-gray-300 px-3 py-2 focus:outline-2 focus:outline-blue-500"
        />
      )}

      {terms.length === 0 ? (
        <p className="text-gray-600">Noch keine Begriffe. Lass Félix mit „Aus Datei sammeln“ welche heraussuchen, oder leg mit „Neuer Begriff“ selbst einen an.</p>
      ) : shown.length === 0 ? (
        <p className="text-gray-600">Kein Begriff passt zu „{filter}“.</p>
      ) : (
        <dl className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
          {shown.map((t) => (
            <div key={t.id} className="p-4">
              <dt className="font-semibold"><Rich text={t.term} /></dt>
              <dd className="mt-1 whitespace-pre-wrap text-gray-700"><Rich text={t.definition} /></dd>
              <dd className="mt-2 flex flex-wrap items-center gap-4 text-sm">
                {t.source && (
                  <button className="mr-auto text-gray-500 hover:underline" onClick={() => openSource(t.source!)}>
                    {t.source.label}
                  </button>
                )}
                <button className="text-blue-700 hover:underline" onClick={() => setEditing(t)}>
                  Bearbeiten
                </button>
                <button className="text-red-700 hover:underline" onClick={() => remove(t)}>
                  Löschen
                </button>
              </dd>
            </div>
          ))}
        </dl>
      )}

      {editing && (
        <CardEditor
          title={editing === 'new' ? 'Neuer Begriff' : 'Begriff bearbeiten'}
          labels={['Begriff', 'Erklärung']}
          initial={editing === 'new' ? { front: '', back: '' } : { front: editing.term, back: editing.definition }}
          onClose={() => setEditing(null)}
          onSave={async ({ front, back }) => {
            const body = { term: front, definition: back }
            if (editing === 'new') await send('POST', '/glossary', { ...body, module_id: moduleId })
            else await send('PATCH', `/glossary/${editing.id}`, body)
            await load()
          }}
        />
      )}
      {dialog}
    </div>
  )
}
