# Félix improvements inspired by Open Notebook

Date: 2026-11-19

## Rules

- Keep document processing local and use only synthetic or approved open-access test data.
- Reuse SQLite, LanceDB, the existing React components and the current streaming protocol.
- Preserve existing files, chat histories and module/folder chat behavior.
- Do not commit, push, or create a pull request. The user runs the Git/GitHub commands.
- The first four improvements are implemented. Job recovery and study summaries remain planned.

## 1. Chat with selected files — implemented

### Behavior

- In a new chat, choose one or several indexed files within the current module/folder, or across all modules.
- Add a direct “Mit dieser Datei chatten” action beside an indexed file in the file browser.
- Save the selection with the chat and show its filenames when reopening it.
- Retrieve relevant passages only from the selected files; do not send entire documents to the model.
- Renaming a file preserves its selection. Deleting a selected file must never expand the search to other files.
- A selected file moved out of the chat's module/folder or no longer indexed is excluded. If none remain usable, explain that without calling the model.
- Keep the existing three/five-source limits, citations and follow-up handling.

### Implementation

- Add an additive SQLite migration for explicit file scope and chat/file associations with foreign keys.
- Extend chat creation, listing, loading and scope updates with `file_ids` (`null` means the existing module/folder search).
- Validate selected IDs, indexing status and membership in the chosen module/folder on the backend.
- Extend the shared search helper with an optional file filter and intersect it with the existing folder filter.
- Add file selection to the chat UI and connect the file browser shortcut through App, Files and FolderTree.
- Update API types and the user guide. Add no dependencies.

### Verification

- Test single-file and multiple-file retrieval, stored selections, follow-up questions and unchanged unrestricted chats.
- Test invalid IDs, unavailable files, folder boundaries, file moves/deletions, empty selections and migration of existing chats.
- Run the backend tests and frontend lint/build. Exercise the UI with synthetic data if a local browser is available.
- Review the diff and document any checks that could not be completed.

### Results (2026-11-19)

- Chat/search tests: **43 passed** using synthetic documents, fake embeddings and a fake chat model.
- Full backend suite: **184 passed, 5 skipped**, including real Docling/OCR. The suite needed execution outside the filesystem sandbox because local test-server binds and Apple Vision OCR failed inside it.
- Frontend: `npm run lint` completed with warnings in unchanged files; `npm run build` passed with the existing large-bundle warning.
- `git diff --check` passed. No dependencies were added and no commits, pushes or pull requests were created.
- Browser verification could not run because the browser access host was unavailable. Safari/pywebview and Intel/Windows manual checks remain pending.
- To check manually with synthetic uploads: create a new chat, enable “Nur ausgewählte Dateien verwenden”, select two files and ask a question. Verify the sources and saved selection, reopen the chat, and try the file-browser shortcut. Delete a selected test file and confirm the chat does not substitute other files.

## 2. Save answers as notes — implemented

- Add “Als Notiz speichern” to completed answers, with a destination module.
- Reuse the existing Markdown note endpoints; save the question, answer and source references.
- Label generated notes as AI-generated and allow review/editing before treating them as study material.
- Test saved content, destination selection and failures without losing the original answer.

### Implementation

- Add the action below saved, completed chat answers. Choose a destination module (current module first) and a note name using the existing dialogs.
- Preserve the full question, answer, citation numbers and source labels/locations in Markdown, with a visible AI-generated label.
- Extend the existing note creation endpoint with optional initial text, written in the same atomic file operation as the new note. Existing blank-note callers keep working.
- Open the existing note editor after saving; index the note only when the user finishes reviewing it with “Fertig”.
- Keep the original chat unchanged on cancellation or errors. Do not add a model call, dependency or database migration.
- Verify Markdown formatting with Node's built-in test runner and initial content, destinations, collisions and write failures with backend tests.
- Reset the shared dialog's input between differently titled steps, so the module selection cannot become the following note name.

### Results (2026-11-19)

- Full backend suite: **189 passed, 5 skipped**, run outside the sandbox for loopback test servers and Apple Vision OCR. The focused notes/chat run passed all **43** tests.
- Frontend: **3 tests passed** with `npm test`; lint completed with pre-existing warnings and the production build passed with the existing bundle-size warning.
- Tests cover question/answer formatting, formulas, citation numbers, uncited-source labelling, module/folder destinations, delayed indexing, filename collisions, input validation and atomic rollback after a failed file write.
- Existing blank-note callers remain compatible. No model call, dependency or database migration was added. No commit, push or pull request was created.
- Browser access was checked again but the browser host remains unavailable; visual Safari/pywebview and target-hardware checks are pending.
- Manual checks are listed in `TESTEN.md`: verify the selected module and note name, cancel without creating a file, review/edit the saved note, and confirm “Fertig” indexes it while the original chat stays intact.

## 3. Detect incomplete model output — implemented

- Inspect termination metadata from Ollama and OpenAI-compatible providers.
- Preserve partial chat answers with a clear warning; reject incomplete structured generation.
- Add provider tests for normal completion, generation limits and empty output.

### Implementation

- Check Ollama's `done`/`done_reason` and OpenAI-compatible `finish_reason`/`[DONE]` before treating a stream as successful.
- Turn generation limits, filtered/non-text responses, missing completion markers and transport interruptions into readable `ProviderError` messages.
- Reuse the chat's existing error event and persisted interruption warning; retain received text and source references.
- Reject incomplete structured responses before parsing their content, including responses that contain valid JSON despite a generation-limit signal.
- Reject empty replies and JSON values that are not objects. Keep normal completions without optional finish-reason metadata compatible.
- Add mocked provider tests and integration checks through chat and learning jobs. Keep all test content synthetic and local.
- Protocol references: [Ollama chat](https://docs.ollama.com/api/chat), [Chat Completions streaming](https://developers.openai.com/api/reference/resources/chat/subresources/completions/streaming-events).

### Results (2026-11-19)

- Focused provider/chat/learning/settings checks: **138 passed, 5 slow tests deselected**. Full backend suite after final changes: **264 passed, 5 skipped**, including real Docling/OCR, outside the sandbox for loopback and Apple Vision support.
- Added mocked coverage for both protocols: normal/optional termination metadata, generation limits, final chunks containing text, EOF and transport interruptions, empty/whitespace-only replies, malformed JSON, non-object JSON, early cancellation and resource cleanup.
- Integration checks prove partial chat text and sources remain saved with an interruption warning, while empty replies save no messages. Incomplete but syntactically valid JSON cannot create cards/glossary entries or become a quiz question/grade.
- The existing frontend error display and saved chat warnings are reused. No frontend, dependency or database changes were needed; frontend checks were not rerun for this backend-only feature.
- `git diff --check` passed. No commits, pushes or pull requests were created; unrelated pre-existing edits remain untouched.
- Live Ollama/provider and target-hardware checks remain pending. Successful termination metadata cannot identify omissions in an otherwise normally completed answer.

## 4. Enforce local-only processing — implemented

- Reject remote inference endpoints at settings validation and before content-bearing requests.
- Handle remote endpoints already stored in settings with a readable local error.
- Cover embeddings, chat and learning functions; preserve consent-based telemetry separately.
- Test blocked remote destinations without making external requests.

### Implementation

- Use one URL validator shared by settings, model providers, embeddings, setup and connection checks. Accept HTTP(S) on `127.0.0.1`, `localhost` and `[::1]` only; pin `localhost` to `127.0.0.1` before requests.
- Reject remote/LAN addresses, credentials in URLs, query strings, fragments and malformed addresses before any model request.
- Disable environment proxies and redirect following for model HTTP requests, so approved local addresses cannot redirect document content elsewhere.
- Validate changed addresses before saving settings. Leave legacy remote values visible for repair, but block their use and explain the block in the existing banner.
- Keep local OpenAI-compatible servers available and update the settings text to describe local providers only.
- Preserve model downloads via local Ollama and consent-based PostHog separately; do not change telemetry's outbound policy.
- Test address parsing, stored legacy settings, all content-bearing routes, proxy handling, redirects and continued local operation using synthetic inputs.
- Boundary: Félix controls its own request destinations. The configured local model service must also execute models locally; it must not forward content to a cloud backend. The app cannot enforce another process's outbound policy.

### Results (2026-11-19)

- Full backend suite: **308 passed, 5 skipped**, including real Docling/OCR and the local setup test server. The focused provider/settings/chat run passed **158 tests** before the final provider-switch regression was added.
- Frontend: **3 tests passed**, lint completed with pre-existing warnings, and the final production build passed with the existing bundle-size warning.
- Tests cover explicit loopback addresses, malformed/remote/LAN addresses, credential/query/fragment rejection, no DNS lookup for rejected inputs, settings rollback and repair of stored legacy values.
- Intercepted HTTP tests set dummy proxy variables and return remote 307 redirects; model, embedding, warmup, setup and connection requests stay addressed to loopback without following them.
- Integration checks block chat/cards/glossary/quiz content from legacy remote providers. The actual app embedding path pauses indexing and leaves the file pending, with no HTTP request made.
- Consent-based telemetry tests still pass. No dependency, database migration, commit, push or pull request was added; unrelated working-tree changes remain untouched.
- Visual UI, live model-server and Intel/Windows hardware checks remain pending. Use locally executed models in the local server; forwarding by another process is outside this app's control.

## 5. Preserve background-job status — planned

- Persist basic card/glossary job metadata in SQLite.
- Mark unfinished jobs as interrupted after restart and retain the already saved results.
- Offer an explicit retry with duplicate handling. Automatic mid-job resumption is outside this first version.
- Test restart recovery and partial results.

## 6. Generate study summaries — planned

- Start with one fixed “Lernzusammenfassung erstellen” action per file.
- Reuse batching and background jobs, cover the whole document and keep page references.
- Present a draft for review before saving it as a Markdown note.
- Evaluate factual accuracy, coverage and runtime with the approved test corpus, including Intel hardware before release.

## Delivery

- Report changed behavior, checks and remaining limitations.
- Provide explicit `git add`, commit, push and pull-request commands listing only this task's files.
- Leave the user's existing unrelated working-tree changes untouched.
