import { useState, type DragEvent, type ReactNode } from 'react'
import { formatSize, isMedia, rawUrl, type FileItem, type FileStatus, type Folder, type Kind } from './api'
import { Icon } from './Icon'

export const DRAG_TYPE = 'application/x-studirag'

export type Actions = {
  openFile: (f: FileItem) => void
  chat: (f: FileItem) => void
  retry: (f: FileItem) => void
  groqReady: boolean
  transcription: (f: FileItem, groq: boolean) => void // Aufnahme lokal oder über Groq abschreiben
  makeCards: (f: FileItem) => void
  summarize: (f: FileItem) => void
  write: (f: FileItem) => void
  newFolder: (parent: Folder) => void
  claude: (f: Folder) => void // für Claude freigeben bzw. aufheben (FEL-185)
  claudeShared: (f: Folder) => boolean
  rename: (kind: Kind, item: Folder | FileItem) => void
  move: (kind: Kind, item: Folder | FileItem) => void
  remove: (kind: Kind, item: Folder | FileItem) => void
  drop: (folderId: number, e: DragEvent) => void
}

type TreeProps = {
  parentId: number
  folders: Map<number | null, Folder[]>
  files: Map<number, FileItem[]>
  open: Set<number>
  toggle: (id: number) => void
  actions: Actions
  depth?: number
}

/** Was gerade in der Ablage gezogen wird. Nur im Speicher: Drag-Daten kann auch eine fremde Webseite setzen. */
export let dragged: { kind: Kind; id: number } | null = null

const startDrag = (kind: Kind, id: number) => (e: DragEvent) => {
  e.stopPropagation()
  dragged = { kind, id }
  e.dataTransfer.setData(DRAG_TYPE, JSON.stringify({ kind, id })) // nur damit jeder Browser das Ziehen startet; gelesen wird es nicht
}

export const endDrag = () => {
  dragged = null
}

export function FolderTree(p: TreeProps) {
  const depth = p.depth ?? 0
  return (
    <ul className="relative">
      {/* Gepunktete Führungslinie unter dem Pfeil des Elternordners */}
      {depth > 0 && <span aria-hidden className="absolute top-0 bottom-1 border-l border-dotted border-gray-400" style={{ left: depth * 20 - 9 }} />}
      {(p.folders.get(p.parentId) ?? []).map((f) => (
        <FolderRow key={f.id} {...p} folder={f} depth={depth} />
      ))}
      {(p.files.get(p.parentId) ?? []).map((f) => (
        <FileRow key={f.id} file={f} depth={depth} actions={p.actions} />
      ))}
    </ul>
  )
}

function FolderRow({ folder, depth, ...p }: TreeProps & { folder: Folder; depth: number }) {
  const [over, setOver] = useState(false)
  const isOpen = p.open.has(folder.id)
  return (
    <li>
      <div
        draggable
        onDragStart={startDrag('folder', folder.id)}
        onDragEnd={endDrag}
        onDragOver={(e) => {
          e.preventDefault()
          e.stopPropagation()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          setOver(false)
          p.actions.drop(folder.id, e)
        }}
        className={`group relative flex items-center rounded-md pr-2 ${over ? 'bg-blue-100 ring-2 ring-blue-400' : 'hover:bg-gray-100'}`}
        style={{ paddingLeft: depth * 20 + 4 }}
      >
        <button
          onClick={() => p.toggle(folder.id)}
          aria-expanded={isOpen}
          className="flex min-w-0 flex-1 items-center gap-2 py-1.5 text-left"
        >
          <span className="flex w-4 justify-center text-gray-500">
            <Icon name={isOpen ? 'chevronDown' : 'chevronRight'} scale={1} />
          </span>
          <Icon name={isOpen ? 'folderOpen' : 'folder'} />
          <span className="truncate">{folder.name}</span>
          {p.actions.claudeShared(folder) && <span className="smallcaps shrink-0 text-blue-700" title="Für Claude freigegeben">Claude</span>}
        </button>
        <RowActions>
          <RowButton onClick={() => p.actions.newFolder(folder)}>Neuer Ordner</RowButton>
          <RowButton onClick={() => p.actions.rename('folder', folder)}>Umbenennen</RowButton>
          <RowButton onClick={() => p.actions.claude(folder)}>{p.actions.claudeShared(folder) ? 'Claude-Freigabe aufheben' : 'Für Claude freigeben'}</RowButton>
          <RowButton onClick={() => p.actions.move('folder', folder)}>Verschieben</RowButton>
          <RowButton onClick={() => p.actions.remove('folder', folder)}>Löschen</RowButton>
        </RowActions>
      </div>
      {isOpen && <FolderTree {...p} parentId={folder.id} depth={depth + 1} />}
    </li>
  )
}

const BADGES: Record<FileStatus, { text: string; className: string } | null> = {
  pending: { text: 'wartet', className: 'text-gray-600' },
  processing: { text: 'wird gelesen …', className: 'bg-mint text-ink' },
  done: null,
  error: { text: 'Fehler', className: 'text-red-700' },
  unsupported: { text: 'nicht durchsuchbar', className: 'text-gray-500' },
}

function FileRow({ file, depth, actions }: { file: FileItem; depth: number; actions: Actions }) {
  const badge = BADGES[file.status]
  const waiting = isMedia(file.name) && (file.status === 'pending' || file.status === 'error') // Wahl lokal/Groq nur vor dem Abschreiben
  return (
    <li>
      <div
        draggable
        onDragStart={startDrag('file', file.id)}
        onDragEnd={endDrag}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => actions.drop(file.folder_id, e)}
        className="group relative flex items-center rounded-md pr-2 hover:bg-gray-100"
        style={{ paddingLeft: depth * 20 + 24 }}
      >
        <button onClick={() => actions.openFile(file)} className="flex min-w-0 flex-1 items-start gap-2 py-1.5 text-left">
          <Icon name="file" className="mt-[3px] text-gray-600" />
          <span className="min-w-0">
            <span className="block truncate">{file.name}</span>
            {file.error && <span className="block text-sm text-red-700">{file.error}</span>}
          </span>
          {badge && (
            <span className={`tag mt-[3px] shrink-0 ${badge.className}`}>
              {file.status === 'processing' && isMedia(file.name) ? 'wird abgeschrieben …' : badge.text}
              {file.transcribe_with === 'groq' && file.status !== 'error' ? ' (Groq)' : ''}
            </span>
          )}
          <span className="ml-auto shrink-0 pl-3 font-mono text-xs text-gray-500">{formatSize(file.size)}</span>
        </button>
        <RowActions>
          {file.status === 'error' && <RowButton onClick={() => actions.retry(file)}>Erneut versuchen</RowButton>}
          {waiting && file.transcribe_with !== 'groq' && actions.groqReady && (
            <RowButton onClick={() => actions.transcription(file, true)}>Mit Groq abschreiben</RowButton>
          )}
          {waiting && file.transcribe_with === 'groq' && <RowButton onClick={() => actions.transcription(file, false)}>Doch lokal abschreiben</RowButton>}
          {file.status === 'done' && <RowButton onClick={() => actions.chat(file)}>Mit dieser Datei chatten</RowButton>}
          {file.status === 'done' && <RowButton onClick={() => actions.makeCards(file)}>Karteikarten</RowButton>}
          {file.status === 'done' && <RowButton onClick={() => actions.summarize(file)}>Lernzusammenfassung erstellen</RowButton>}
          {/\.(md|markdown|txt)$/i.test(file.name) && <RowButton onClick={() => actions.write(file)}>Bearbeiten</RowButton>}
          <a href={rawUrl(file.id, true)} className="rounded px-2 py-1 hover:bg-gray-200">
            Herunterladen
          </a>
          <RowButton onClick={() => actions.rename('file', file)}>Umbenennen</RowButton>
          <RowButton onClick={() => actions.move('file', file)}>Verschieben</RowButton>
          <RowButton onClick={() => actions.remove('file', file)}>Löschen</RowButton>
        </RowActions>
      </div>
    </li>
  )
}

// Aktionen liegen bei Maus-Hover und Tastatur-Fokus über dem rechten Zeilenende (reservieren keinen Platz)
const RowActions = ({ children }: { children: ReactNode }) => (
  <div className="absolute top-1/2 right-1 flex -translate-y-1/2 gap-1 rounded-md bg-gray-100 pl-2 pointer-events-none text-sm text-gray-600 opacity-0 group-focus-within:pointer-events-auto group-focus-within:opacity-100 group-hover:pointer-events-auto group-hover:opacity-100">
    {children}
  </div>
)

const RowButton = ({ onClick, children }: { onClick: () => void; children: ReactNode }) => (
  <button onClick={onClick} className="rounded px-2 py-1 hover:bg-gray-200">
    {children}
  </button>
)
