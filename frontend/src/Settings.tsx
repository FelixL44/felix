import { useEffect, useState, type ReactNode } from 'react'
import { api, modelLabel, send, type Folder, type Settings, type TrackedEvent, type Tree } from './api'
import { UpdateSettings } from './Updates'
import { useDialog } from './Dialog'
import { button } from './Files'
import { StatsInfo } from './Onboarding'
import { preview, SOUNDS } from './reward'

type Problem = { title: string; help: string }
type Props = { tree: Tree; settings: Settings; busy: boolean; onSaved: (s: Settings) => void; reloadTree: () => void; onTour: () => void }

const field = 'w-full rounded-md border border-gray-300 px-3 py-2 focus:outline-2 focus:outline-blue-500'

export function SettingsPage({ tree, settings, busy, onSaved, reloadTree, onTour }: Props) {
  const [form, setForm] = useState({ ...settings, openai_api_key: '' })
  const [models, setModels] = useState<string[] | string>([]) // string = warum es keine Liste gibt
  const [problems, setProblems] = useState<Problem[] | null>(null)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const { ask, dialog } = useDialog()
  const set = (changes: Partial<typeof form>) => setForm((f) => ({ ...f, ...changes }))

  const loadModels = () => api<string[]>('/models').then(setModels).catch((e) => setModels(e.message))
  useEffect(() => {
    loadModels()
  }, [])

  async function save() {
    setMessage(null)
    const reindex = form.embed_model !== settings.embed_model
    if (
      reindex &&
      (await ask({
        title: 'Embedding-Modell wechseln?',
        message: 'Danach werden alle Dateien neu indexiert. Das läuft im Hintergrund, kann aber dauern. Bis dahin findet die Suche nur einen Teil.',
        confirm: 'Wechseln und neu indexieren',
      })) === null
    )
      return
    const { openai_api_key, ...rest } = form
    try {
      const saved = await send<Settings>('PUT', '/settings', {
        provider: rest.provider,
        ollama_url: rest.ollama_url,
        ...(rest.provider === 'openai' ? { openai_url: rest.openai_url } : {}),
        chat_model: rest.chat_model,
        cards_model: rest.cards_model,
        embed_model: rest.embed_model,
        temperature: rest.temperature,
        num_ctx: rest.num_ctx,
        ...(openai_api_key ? { openai_api_key } : {}),
        confirm_reindex: reindex,
      })
      onSaved(saved)
      set({ openai_api_key: '' })
      setMessage({ ok: true, text: 'Gespeichert.' })
      loadModels()
    } catch (e) {
      setMessage({ ok: false, text: (e as Error).message })
    }
  }

  async function check() {
    setProblems(null)
    setProblems((await send<{ problems: Problem[] }>('POST', '/settings/check')).problems)
  }

  const modules = tree.folders.filter((f) => f.parent_id === null && f.id !== tree.inbox)
  const modelList = Array.isArray(models) ? models : []
  const hasFaecher = Object.keys(settings.faecher ?? {}).length > 0

  return (
    <div className="mx-auto max-w-2xl space-y-8 pb-12">
      <h2 className="text-3xl font-light tracking-[-0.04em]">Einstellungen</h2>

      <Section title="Sprachmodell">
        <p className="text-gray-600">Vivi nutzt nur Modelle, die auf diesem Rechner laufen. Cloud-Modelle aus Ollama erscheinen hier nicht und werden abgelehnt.</p>
        <fieldset className="space-y-2">
          <legend className="mb-1 font-medium">Wo läuft das Modell?</legend>
          <Radio checked={form.provider === 'ollama'} onChange={() => set({ provider: 'ollama' })}>
            Ollama auf diesem Rechner (empfohlen, nichts verlässt den Laptop)
          </Radio>
          <Radio checked={form.provider === 'openai'} onChange={() => set({ provider: 'openai' })}>
            Anderer lokaler Server mit OpenAI-Schnittstelle (z. B. LM Studio)
          </Radio>
        </fieldset>

        <Field label="Ollama-Adresse" hint="Ollama muss auf diesem Rechner laufen, z. B. http://127.0.0.1:11434. Wird immer für die Suche gebraucht.">
          <input className={field} value={form.ollama_url} onChange={(e) => set({ ollama_url: e.target.value })} />
        </Field>
        {form.provider === 'openai' && (
          <>
            <Field label="Server-Adresse" hint="Nur auf diesem Rechner: 127.0.0.1, localhost oder [::1]. Endet meist auf /v1, z. B. http://127.0.0.1:1234/v1.">
              <input className={field} value={form.openai_url} onChange={(e) => set({ openai_url: e.target.value })} />
            </Field>
            <Field label="API-Schlüssel" hint="Nur nötig, wenn der Server einen verlangt.">
              <input
                type="password"
                className={field}
                value={form.openai_api_key}
                placeholder={settings.openai_api_key_set ? 'gespeichert (zum Ändern neu eingeben)' : ''}
                onChange={(e) => set({ openai_api_key: e.target.value })}
              />
            </Field>
          </>
        )}

        <Field
          label="Chat-Modell"
          hint={typeof models === 'string' ? models : 'Fehlt ein Modell? Im Programm „Terminal“: ollama pull qwen3.5:9b'}
        >
          {modelList.length ? (
            <select className={field} value={form.chat_model} onChange={(e) => set({ chat_model: e.target.value })}>
              {!modelList.includes(form.chat_model) && <option value={form.chat_model}>{form.chat_model || 'Bitte wählen …'}</option>}
              {modelList.map((m) => (
                <option key={m} value={m}>{modelLabel(settings, m)}</option>
              ))}
            </select>
          ) : (
            <input className={field} value={form.chat_model} onChange={(e) => set({ chat_model: e.target.value })} />
          )}
        </Field>
        <Field label="Modell für Karteikarten, Glossar und Abfragen" hint="Hier zählt Genauigkeit mehr als Tempo, deshalb darf es das gründlichere Modell sein. Kleine Modelle machten im Test inhaltliche Fehler.">
          <select className={field} value={form.cards_model} onChange={(e) => set({ cards_model: e.target.value })}>
            {!modelList.includes(form.cards_model) && <option value={form.cards_model}>{form.cards_model || 'Bitte wählen …'}</option>}
            {modelList.map((m) => (
              <option key={m} value={m}>{modelLabel(settings, m)}</option>
            ))}
          </select>
        </Field>
        <Field label="Embedding-Modell" hint="Für die Suche. Ein Wechsel indexiert alle Dateien neu. Standard: bge-m3.">
          <input className={field} value={form.embed_model} onChange={(e) => set({ embed_model: e.target.value })} />
        </Field>
        <Field label={`Temperatur: ${form.temperature.toFixed(1).replace('.', ',')}`} hint="Niedrig = sachlich und nah an den Quellen (empfohlen 0,2). Höher = freier formuliert.">
          <input type="range" min={0} max={1} step={0.1} value={form.temperature} onChange={(e) => set({ temperature: Number(e.target.value) })} className="w-full" />
        </Field>
        <Field label="Kontextlänge" hint="Wie viel Text das Modell auf einmal liest. 8192 reicht für Quellen und Gesprächsverlauf; mehr braucht mehr Arbeitsspeicher.">
          <select className={field} value={form.num_ctx} onChange={(e) => set({ num_ctx: Number(e.target.value) })}>
            {[4096, 8192, 16384, 32768].map((n) => (
              <option key={n} value={n}>
                {n.toLocaleString('de-DE')} Tokens
              </option>
            ))}
          </select>
        </Field>

        <div className="flex flex-wrap items-center gap-3 pt-2">
          <button onClick={save} className="rounded-full bg-blue-600 px-4 py-2 font-medium text-white hover:bg-blue-700">
            Speichern
          </button>
          <button onClick={check} className={button}>
            Verbindung testen
          </button>
          {message && (
            <span role="status" className={message.ok ? 'text-green-700' : 'text-red-700'}>
              {message.text}
            </span>
          )}
        </div>
        {problems && (
          <div role="status" className={`rounded-md border px-4 py-3 ${problems.length ? 'border-amber-300 bg-amber-50' : 'border-green-200 bg-green-50 text-green-800'}`}>
            {problems.length === 0
              ? 'Alles bereit: Ollama läuft und die Modelle sind da.'
              : problems.map((p) => (
                  <div key={p.title} className="mb-2 last:mb-0">
                    <p className="font-medium">{p.title}</p>
                    <p className="text-gray-700">{p.help}</p>
                  </div>
                ))}
          </div>
        )}
      </Section>

      {modules.length > 0 && (
        <Section title="Modell und Fach pro Modul">
          <p className="text-gray-600">
            Optional, z. B. ein stärkeres Modell für Statistik.
            {hasFaecher && ' Mit einem Fach (z. B. Jura) legt Vivi die passenden Gesetze in den Ordner „Gesetze“ des Moduls und findet die richtigen Paragraphen auch bei Fragen in Alltagssprache.'}
          </p>
          {modules.map((m) => (
            <Field key={m.id} label={m.name}>
              <div className="flex gap-2">
              <select
                aria-label={`Modell für ${m.name}`}
                className={field}
                value={m.chat_model ?? ''}
                onChange={(e) => send('PATCH', `/folders/${m.id}`, { chat_model: e.target.value || null }).then(reloadTree)}
              >
                <option value="">{m.fach && settings.faecher[m.fach] ? `${settings.faecher[m.fach]}-Modell, falls installiert, sonst Standard` : `Standard (${settings.chat_model ? modelLabel(settings, settings.chat_model) : 'nicht gewählt'})`}</option>
                {m.chat_model && !modelList.includes(m.chat_model) && <option value={m.chat_model}>{modelLabel(settings, m.chat_model)} (nicht installiert)</option>}
                {modelList.map((model) => (
                  <option key={model} value={model}>{modelLabel(settings, model)}</option>
                ))}
              </select>
              {hasFaecher && (
                <select
                  aria-label={`Fach für ${m.name}`}
                  className={`${field} max-w-48`}
                  value={m.fach ?? ''}
                  onChange={(e) => send('PATCH', `/folders/${m.id}`, { fach: e.target.value || null }).then(reloadTree)}
                >
                  <option value="">Kein Fach</option>
                  {Object.entries(settings.faecher).map(([id, name]) => <option key={id} value={id}>Fach: {name}</option>)}
                </select>
              )}
              </div>
            </Field>
          ))}
        </Section>
      )}

      {modules.length > 0 && (
        <Section title="Freigaben für Cloud-Modelle">
          <p className="text-gray-600">
            Standard: Alles bleibt auf diesem Rechner. Hier legst du fest, welche Anbieter Ausschnitte aus einem Ordner bekommen dürfen,
            wenn du im Chat eines ihrer Modelle wählst. Unterordner übernehmen die Einstellung darüber, außer du stellst sie selbst ein.
          </p>
          <Freigaben tree={tree} anbieter={settings.anbieter} ask={ask} reloadTree={reloadTree} />
        </Section>
      )}

      <Section title="Vivi">
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            const user_name = String(new FormData(e.currentTarget).get('name') ?? '').trim()
            if (user_name) send<Settings>('PUT', '/settings', { user_name }).then(onSaved)
          }}
        >
          <label className="block min-w-48 flex-1 space-y-1">
            <span className="font-medium">So nennt dich Vivi</span>
            <input name="name" maxLength={40} defaultValue={settings.user_name} className={field} />
          </label>
          <button type="submit" className={button}>
            Speichern
          </button>
        </form>
        <p className="text-gray-600">Vivi prüft die Einrichtung (Ollama, Modelle) und zeigt dir die App noch einmal.</p>
        <button className={button} onClick={onTour}>
          Einrichtung und Rundgang mit Vivi
        </button>
      </Section>

      <Section title="Darstellung">
        <fieldset className="space-y-2">
          <legend className="sr-only">Hell oder dunkel</legend>
          {(
            [
              ['system', 'Wie im System eingestellt'],
              ['light', 'Hell'],
              ['dark', 'Dunkel'],
            ] as const
          ).map(([theme, label]) => (
            <Radio key={theme} checked={settings.theme === theme} onChange={() => send<Settings>('PUT', '/settings', { theme }).then(onSaved)}>
              {label}
            </Radio>
          ))}
        </fieldset>
      </Section>

      <Section title="Töne">
        <p className="text-gray-600">Ein kurzer Ton bei richtigen Antworten, eine kleine Fanfare, wenn eine Lernrunde geschafft ist. Beim Auswählen hörst du ihn.</p>
        <fieldset className="space-y-2">
          <legend className="sr-only">Ton wählen</legend>
          {SOUNDS.map(([sound, label]) => (
            <Radio
              key={sound}
              checked={settings.sound === sound}
              onChange={() => {
                preview(sound)
                send<Settings>('PUT', '/settings', { sound }).then(onSaved)
              }}
            >
              {label}
            </Radio>
          ))}
        </fieldset>
      </Section>

      <Recordings settings={settings} onSaved={onSaved} />

      <WebSearchKey settings={settings} onSaved={onSaved} />

      <Privacy settings={settings} onSaved={onSaved} />

      {settings.updates_managed && (
        <Section title="Updates">
          <UpdateSettings settings={settings} onSaved={onSaved} busy={busy} />
        </Section>
      )}

      <Section title="Deine Daten">
        <p>
          Alle Dateien liegen als normale Ordner in <code className="rounded bg-gray-100 px-1">{settings.data_dir}</code>. Du kannst sie auch ohne die App im Finder öffnen.
        </p>
        <p className="text-gray-600">
          Zum Sichern diesen ganzen Ordner kopieren, z. B. mit Time Machine oder auf einen USB-Stick. Der Suchindex darin lässt sich jederzeit neu erzeugen.
        </p>
      </Section>
      {dialog}
    </div>
  )
}

/** Groq-Schlüssel: nur dann gibt es bei wartenden Aufnahmen „Mit Groq abschreiben“ (Standard bleibt lokal). */
function Recordings({ settings, onSaved }: { settings: Settings; onSaved: (s: Settings) => void }) {
  return (
    <Section title="Aufnahmen">
      <p>Vorlesungsaufnahmen schreibt Vivi auf diesem Laptop ab. Das dauert etwa so lange wie die Aufnahme und bleibt privat.</p>
      <p className="text-gray-600">
        Für eigene Aufnahmen, z. B. wenn du mit Freundinnen lernst, kannst du einzelne Dateien stattdessen von Groq abschreiben lassen: viel schneller, aber
        die Aufnahme geht dafür ins Internet (USA), und alle darauf müssen einverstanden sein. Dafür brauchst du einen kostenlosen Schlüssel von
        console.groq.com (unter „Data Controls“ am besten „Zero Data Retention“ einschalten). Danach erscheint bei wartenden Aufnahmen „Mit Groq
        abschreiben“.
      </p>
      <ApiKey label="Groq-API-Schlüssel" name="groq_api_key" isSet={settings.groq_api_key_set} placeholder="gsk_…" onSaved={onSaved} />
    </Section>
  )
}

/** Exa-Schlüssel: erst damit gibt es im Chat den Schalter „Internetsuche“. */
function WebSearchKey({ settings, onSaved }: { settings: Settings; onSaved: (s: Settings) => void }) {
  return (
    <Section title="Internetsuche">
      <p>
        Mit einem Schlüssel von Exa kannst du im Chat „Internetsuche“ einschalten. Vivi sucht dann im Internet statt in deinen Unterlagen und schreibt
        die Antwort wie gewohnt hier auf dem Laptop, mit Belegen. Ein Klick auf einen Beleg öffnet die Seite im Browser.
      </p>
      <p className="text-gray-600">
        Dafür geht deine Frage an Exa (USA), deine Dateien und Notizen nie. Den Schlüssel gibt es auf dashboard.exa.ai, mit 10 $ Guthaben im Monat
        geschenkt; eine Suche kostet etwa 0,7 Cent.
      </p>
      <ApiKey label="Exa-API-Schlüssel" name="exa_api_key" isSet={settings.exa_api_key_set} placeholder="Schlüssel einfügen" onSaved={onSaved} />
    </Section>
  )
}

/** Geheimer Schlüssel: wird gespeichert, aber nie zurückgegeben (nur ob einer gesetzt ist). */
function ApiKey({ label, name, isSet, placeholder, onSaved }: {
  label: string; name: 'groq_api_key' | 'exa_api_key'; isSet: boolean; placeholder: string; onSaved: (s: Settings) => void
}) {
  const [key, setKey] = useState('')
  const [message, setMessage] = useState('')
  const save = (value: string) =>
    send<Settings>('PUT', '/settings', { [name]: value }).then(
      (s) => {
        onSaved(s)
        setKey('')
        setMessage(value ? 'Gespeichert.' : 'Entfernt.')
      },
      (e) => setMessage((e as Error).message),
    )

  return (
    <>
      <Field label={label}>
        <div className="flex gap-2">
          <input
            type="password"
            className={field}
            value={key}
            placeholder={isSet ? 'gespeichert (zum Ändern neu eingeben)' : placeholder}
            onChange={(e) => setKey(e.target.value)}
          />
          <button className={button} disabled={!key.trim()} onClick={() => save(key.trim())}>
            Speichern
          </button>
          {isSet && (
            <button className={button} onClick={() => save('')}>
              Entfernen
            </button>
          )}
        </div>
      </Field>
      {message && <p role="status" className="text-sm text-gray-600">{message}</p>}
    </>
  )
}

function Privacy({ settings, onSaved }: { settings: Settings; onSaved: (s: Settings) => void }) {
  const [events, setEvents] = useState<TrackedEvent[] | null>(null)
  useEffect(() => {
    api<TrackedEvent[]>('/events?limit=50').then(setEvents, () => setEvents([]))
  }, [settings.telemetry])
  const time = (ts: number) => new Date(ts * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })

  return (
    <Section title="Datenschutz">
      <p>
        Deine Unterlagen, Mitschriften, Fragen und Antworten verlassen diesen Laptop nie.
        {settings.groq_api_key_set && ' Ausnahme: Aufnahmen, die du selbst „Mit Groq abschreiben“ lässt.'}
        {settings.exa_api_key_set && ' Ausnahme: Ist im Chat „Internetsuche“ an, geht deine Frage an Exa.'}
      </p>
      <label className="flex items-start gap-3">
        <input
          type="checkbox"
          checked={settings.telemetry === true}
          onChange={(e) => send<Settings>('PUT', '/settings', { telemetry: e.target.checked }).then(onSaved)}
          className="mt-1 h-4 w-4"
        />
        <span>
          <span className="font-medium">Anonyme Nutzungsstatistik senden</span>
          <span className="block text-gray-600">Einmal am Tag an PostHog (Server in der EU). Ausschalten löscht, was noch nicht gesendet ist.</span>
        </span>
      </label>
      <StatsInfo />
      <details>
        <summary className="cursor-pointer font-medium">Was wird gesendet?</summary>
        {events?.length ? (
          <ul className="mt-2 max-h-80 space-y-1 overflow-auto rounded-md bg-gray-50 p-3 font-mono text-xs">
            {events.map((e, i) => (
              <li key={i}>
                <span className="text-gray-500">{time(e.ts)}</span> <span className="font-semibold">{e.name}</span> {JSON.stringify(e.props)}{' '}
                <span className="text-gray-500">{e.sent ? '✓ gesendet' : '· wartet'}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-gray-600">{settings.telemetry ? 'Noch nichts gezählt.' : 'Die Statistik ist aus. Vivi zählt nichts mit.'}</p>
        )}
      </details>
    </Section>
  )
}

/** Je Ordner ein Kästchen pro Anbieter; angezeigt wird, was wirklich gilt (geerbt oder eigene Einstellung). */
function Freigaben({ tree, anbieter, ask, reloadTree }: {
  tree: Tree; anbieter: Record<string, string>; ask: ReturnType<typeof useDialog>['ask']; reloadTree: () => void
}) {
  const byId = new Map(tree.folders.map((f) => [f.id, f]))
  const effective = (f: Folder): string[] => {
    for (let x: Folder | undefined = f; x; x = x.parent_id === null ? undefined : byId.get(x.parent_id)) if (x.freigabe !== null) return x.freigabe
    return []
  }
  const save = (f: Folder, freigabe: string[] | null) => send('PATCH', `/folders/${f.id}`, { freigabe }).then(reloadTree)
  async function toggle(f: Folder, key: string, on: boolean) {
    const now = effective(f)
    if (
      on &&
      (await ask({
        title: `„${f.name}“ für ${anbieter[key]} freigeben?`,
        message: `Wählst du im Chat ein Modell von ${anbieter[key]}, schickt Vivi passende Ausschnitte aus diesem Ordner und seinen Unterordnern dorthin, ` +
          'mit Dateinamen. Was einmal gesendet ist, lässt sich nicht zurückholen; Entfernen gilt nur für künftige Fragen. Darfst du die Unterlagen weitergeben?',
        confirm: 'Freigeben',
      })) === null
    )
      return
    save(f, on ? [...now, key] : now.filter((k) => k !== key))
  }
  const rows = (parent: number | null, depth: number): ReactNode[] =>
    tree.folders
      .filter((f) => f.parent_id === parent && f.id !== tree.inbox)
      .sort((a, b) => a.name.localeCompare(b.name, 'de'))
      .flatMap((f) => [
        <div key={f.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-1" style={{ paddingLeft: depth * 20 }}>
          <span className={`min-w-40 flex-1 ${depth === 0 ? 'font-medium' : ''}`}>{f.name}</span>
          {Object.entries(anbieter).map(([key, label]) => (
            <label key={key} className="flex items-center gap-1.5">
              <input type="checkbox" checked={effective(f).includes(key)} onChange={(e) => toggle(f, key, e.target.checked)} />
              {label}
            </label>
          ))}
          {depth > 0 && f.freigabe !== null && (
            <button className="text-sm text-gray-600 underline" onClick={() => save(f, null)}>wie darüber</button>
          )}
        </div>,
        ...rows(f.id, depth + 1),
      ])
  return <div>{rows(null, 0)}</div>
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-4 rounded-lg border border-gray-200 bg-white p-6">
      <h3 className="text-lg font-semibold">{title}</h3>
      {children}
    </section>
  )
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block space-y-1">
      <span className="font-medium">{label}</span>
      {children}
      {hint && <span className="block text-sm text-gray-600">{hint}</span>}
    </label>
  )
}

function Radio({ checked, onChange, children }: { checked: boolean; onChange: () => void; children: ReactNode }) {
  return (
    <label className="flex items-start gap-2">
      <input type="radio" checked={checked} onChange={onChange} className="mt-1" />
      <span>{children}</span>
    </label>
  )
}
