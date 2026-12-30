import { useEffect, useId, useRef, type ReactNode } from 'react'

/** Native modal dialog: traps focus, closes on Escape and returns focus to the opener. */
export function Modal({ title, onClose, busy = false, children }:
  { title: string; onClose: () => void; busy?: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useEffect(() => {
    const dialog = ref.current!
    const opener = document.activeElement as HTMLElement | null
    dialog.showModal()
    dialog.querySelector<HTMLElement>('[data-autofocus]')?.focus()
    return () => {
      dialog.close()
      if (opener?.isConnected) opener.focus()
    }
  }, [])

  return (
    <dialog
      ref={ref}
      className="modal"
      aria-labelledby={titleId}
      // Escape raises "cancel" on the dialog even when focus has left its controls
      // (a submit button is disabled while saving).
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) onClose()
      }}
      // Browsers may close a dialog despite preventDefault; keep React state in step.
      onClose={() => { if (!ref.current?.open) onClose() }}
    >
      <div className="modal-head">
        <h2 id={titleId}>{title}</h2>
        <button type="button" className="icon-button" onClick={onClose} disabled={busy} aria-label="Close">×</button>
      </div>
      {children}
    </dialog>
  )
}
