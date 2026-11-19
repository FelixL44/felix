# Félix improvements inspired by Open Notebook

Date: 2026-11-19

## Rules

- Keep document processing local and use only synthetic or approved open-access test data.
- Reuse SQLite, LanceDB, the existing React components and the current streaming protocol.
- Preserve existing files, chat histories and module/folder chat behavior.
- Do not commit, push, or create a pull request. The user runs the Git/GitHub commands.
- Selected-file chat is implemented. The other five improvements remain planned.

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

## 2. Save answers as notes — planned

- Add “Als Notiz speichern” to completed answers, with a destination module.
- Reuse the existing Markdown note endpoints; save the question, answer and source references.
- Label generated notes as AI-generated and allow review/editing before treating them as study material.
- Test saved content, destination selection and failures without losing the original answer.

## 3. Detect incomplete model output — planned

- Inspect termination metadata from Ollama and OpenAI-compatible providers.
- Preserve partial chat answers with a clear warning; reject incomplete structured generation.
- Add provider tests for normal completion, generation limits and empty output.

## 4. Enforce local-only processing — planned

- Reject remote inference endpoints at settings validation and before content-bearing requests.
- Handle remote endpoints already stored in settings with a readable local error.
- Cover embeddings, chat and learning functions; preserve consent-based telemetry separately.
- Test blocked remote destinations without making external requests.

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
