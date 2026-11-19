import { useEffect, useRef, useState } from 'react'
import { api, send, type Job } from './api'

export function useJobs(kind: Job['kind'], moduleId: number | null, onDone?: () => void) {
  const [jobs, setJobs] = useState<Job[]>([])
  const [error, setError] = useState('')
  const finished = useRef(new Set<string>())
  useEffect(() => {
    let mounted = true
    const poll = () => api<Job[]>(`/jobs?kind=${kind}`).then(async (all) => {
      if (!mounted) return
      const mine = all.filter((j) => moduleId === null || j.module_id === moduleId)
      setJobs(mine)
      const changed = mine.filter((j) => !['waiting', 'running'].includes(j.status) && !finished.current.has(`${j.id}-${j.attempt}`))
      if (changed.length) await onDone?.()
      changed.forEach((j) => finished.current.add(`${j.id}-${j.attempt}`))
      if (mounted) setError('')
    }).catch((e) => { if (mounted) setError(e.message) })
    poll()
    const timer = setInterval(poll, 2000)
    return () => { mounted = false; clearInterval(timer) }
  }, [kind, moduleId, onDone])
  return { jobs, error }
}

export function JobFailures({ jobs, error }: { jobs: Job[]; error: string }) {
  return <>
    {error && <p role="alert" className="mb-3 text-red-700">Aufträge konnten nicht aktualisiert werden: {error}</p>}
    {jobs.filter((j) => j.status === 'error' || j.status === 'interrupted').map((j) => <Failure key={`${j.id}-${j.attempt}`} job={j} />)}
  </>
}

function Failure({ job }: { job: Job }) {
  const [busy, setBusy] = useState(false)
  const [hidden, setHidden] = useState(false) // sofort weg, nicht erst mit der nächsten Abfrage
  const [error, setError] = useState('')
  async function act(action: () => Promise<unknown>, hide = false) {
    setBusy(true)
    setError('')
    try {
      await action()
      if (hide) setHidden(true)
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }
  if (hidden) return null
  return (
    <div role="alert" className="mb-3 rounded-md border border-red-200 bg-red-50 px-4 py-2 text-red-800">
      <p>Auftrag aus „{job.file}“ {job.status === 'interrupted' ? 'unterbrochen' : 'fehlgeschlagen'}: {job.error}</p>
      <p className="text-sm">{job.created} Ergebnisse und {job.next_batch} von {job.total} Teilen gespeichert.</p>
      {job.file_id === null && <p>Die Quelldatei wurde gelöscht.</p>}
      <div className="mt-1 flex gap-4">
        {job.file_id !== null && (
          <button disabled={busy} onClick={() => act(() => send('POST', `/jobs/${job.id}/retry`))} className="underline disabled:opacity-50">
            {busy ? 'Einen Moment …' : 'Erneut versuchen'}
          </button>
        )}
        <button disabled={busy} onClick={() => act(() => send('DELETE', `/jobs/${job.id}`), true)} className="underline disabled:opacity-50">
          Ausblenden
        </button>
      </div>
      {error && <p>{error}</p>}
    </div>
  )
}

/** Abbrechen eines laufenden oder wartenden Auftrags; fortsetzen geht danach mit „Erneut versuchen“. */
export function CancelJob({ job }: { job: Job }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  return <>
    <button
      disabled={busy}
      onClick={() => {
        setBusy(true)
        send('POST', `/jobs/${job.id}/cancel`).catch((e) => {
          setError((e as Error).message)
          setBusy(false)
        })
      }}
      className="ml-2 underline disabled:opacity-50"
    >
      {busy ? 'Wird abgebrochen …' : 'Abbrechen'}
    </button>
    {error && <span className="ml-2 text-red-700">{error}</span>}
  </>
}
