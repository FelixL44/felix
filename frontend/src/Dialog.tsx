import { useEffect, useRef, useState } from 'react'

// Eigener Dialog statt window.prompt/confirm: die funktionieren im App-Fenster (WebKit) nicht zuverlässig
type Ask = {
  title: string
  message?: string
  input?: string
  options?: { value: string; label: string }[]
  confirm?: string
  danger?: boolean
}

export function useDialog() {
  const [state, setState] = useState<(Ask & { resolve: (v: string | null) => void }) | null>(null)
  const ask = (a: Ask) => new Promise<string | null>((resolve) => setState({ ...a, resolve }))
  const close = (value: string | null) => {
    state?.resolve(value)
    setState(null)
  }
  // React kann aufeinanderfolgende Dialoge bündeln; jeder Schritt braucht seinen eigenen Eingabewert.
  return { ask, dialog: state && <DialogView key={state.title} {...state} onClose={close} /> }
}

function DialogView({ title, message, input, options, confirm = 'OK', danger, onClose }: Ask & { onClose: (v: string | null) => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const [value, setValue] = useState(input ?? options?.[0]?.value ?? '')
  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal() // StrictMode ruft Effekte doppelt auf
  }, [])
  const field = 'w-full rounded-md border border-gray-300 px-3 py-2 focus:outline-2 focus:outline-blue-500'

  return (
    <dialog ref={ref} onCancel={() => onClose(null)} className="m-auto rounded-xl p-0 shadow-xl backdrop:bg-black/30">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (input === undefined || value.trim()) onClose(value)
        }}
        className="w-[26rem] max-w-full space-y-4 p-6"
      >
        <h2 className="text-lg font-semibold">{title}</h2>
        {message && <p className="text-gray-600">{message}</p>}
        {input !== undefined && (
          <input autoFocus aria-label={title} value={value} onChange={(e) => setValue(e.target.value)} className={field} />
        )}
        {options && (
          <select autoFocus aria-label={title} value={value} onChange={(e) => setValue(e.target.value)} className={field}>
            {options.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        )}
        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={() => onClose(null)} className="rounded-md px-4 py-2 hover:bg-gray-100">
            Abbrechen
          </button>
          <button
            type="submit"
            autoFocus={input === undefined && !options}
            className={`rounded-full px-4 py-2 font-medium text-white ${danger ? 'bg-red-600 hover:bg-red-700' : 'bg-blue-600 hover:bg-blue-700'}`}
          >
            {confirm}
          </button>
        </div>
      </form>
    </dialog>
  )
}
