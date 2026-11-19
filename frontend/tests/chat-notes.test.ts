import assert from 'node:assert/strict'
import test from 'node:test'
import { chatNoteText, type Message, type Source } from '../src/api.ts'

const sources: Source[] = [
  { n: 1, file_id: 7, file: 'Skript.pdf', module: 'Statistik', folder: 'Paper', page: 12, label: 'Skript.pdf, S. 12', text: 'Teststärke' },
  { n: 2, file_id: 8, file: 'Folien.pptx', module: 'Statistik', folder: 'Vorlesungsfolien', page: 4, label: 'Folien.pptx, Folie 4', text: 'Fehlerarten' },
]

test('saved note preserves the question, Markdown, formulas and the cited source numbers', () => {
  const question = 'Was bedeutet Teststärke?\nUnd $1-\\beta$?'
  const answer = '**Power** ist $1-\\beta$ [2].\n\n- Ein Beispiel [2].'
  const message: Message = { id: 3, role: 'assistant', content: answer, sources }
  const original = structuredClone(message)
  const note = chatNoteText('Teststärke', question, message)

  assert.ok(note.startsWith('# Teststärke\n\n**KI-generiert von Félix.'))
  assert.ok(note.includes(`## Frage\n\n${question}`))
  assert.ok(note.includes(`## Antwort\n\n${answer}`))
  assert.ok(note.includes('## Quellen\n\n- [2] Folien.pptx, Folie 4 — Statistik / Vorlesungsfolien'))
  assert.ok(!note.includes('Skript.pdf'))
  assert.deepEqual(message, original)
})

test('retrieved sources without inline citations are labelled as uncited', () => {
  const note = chatNoteText('Notiz', 'Was ist Power?', { role: 'assistant', content: 'Eine Antwort ohne Beleg.', sources })
  assert.ok(note.includes('## Gefundene Stellen (nicht in der Antwort zitiert)'))
  assert.ok(note.includes('- [1] Skript.pdf, S. 12 — Statistik / Paper'))
  assert.ok(note.includes('- [2] Folien.pptx, Folie 4'))
  assert.ok(!note.includes('## Quellen'))
})

test('an answer without sources has no invented or empty references section', () => {
  const note = chatNoteText('Notiz', 'Was steht dazu?', { role: 'assistant', content: 'Dazu habe ich nichts gefunden.' })
  assert.ok(note.includes('Dazu habe ich nichts gefunden.'))
  assert.ok(!note.includes('## Quellen'))
  assert.ok(!note.includes('## Gefundene Stellen'))
})
