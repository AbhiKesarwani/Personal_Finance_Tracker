import { useState, type FormEvent } from 'react'
import { parseError, writeErrorText, type ApiError } from '../api/errors'
import { useCreateTransaction } from '../hooks/queries'
import type { Transaction, TransactionType } from '../types/api'
import { amountError } from '../utils/money'
import { Modal } from './Modal'

export function AddTransactionForm({ onClose, onCreated }:
  { onClose: () => void; onCreated: (transaction: Transaction) => void }) {
  const [description, setDescription] = useState('')
  const [amount, setAmount] = useState('')
  const [type, setType] = useState<TransactionType>('expense')
  const [checked, setChecked] = useState(false)
  const [failure, setFailure] = useState<ApiError | null>(null)
  const create = useCreateTransaction()

  const length = [...description.trim()].length
  const descriptionError = length === 0 ? 'Enter a description.'
    : length > 255 ? 'Description cannot exceed 255 characters.' : null
  const moneyError = amountError(amount)

  function submit(event: FormEvent) {
    event.preventDefault()
    setChecked(true)
    setFailure(null)
    if (descriptionError || moneyError || create.isPending) return
    create.mutate(
      { description: description.trim(), amount: amount.trim(), transaction_type: type },
      { onSuccess: onCreated, onError: (error) => setFailure(parseError(error)) },
    )
  }

  return (
    <Modal title="Add transaction" onClose={onClose} busy={create.isPending}>
      <form onSubmit={submit} noValidate>
        <fieldset className="segmented">
          <legend>Type</legend>
          {(['expense', 'income'] as const).map((value) => (
            <label key={value} className={value}>
              <input type="radio" name="type" value={value} checked={type === value} onChange={() => setType(value)} />
              <span>{value === 'expense' ? 'Expense' : 'Income'}</span>
            </label>
          ))}
        </fieldset>
        <label className="field">
          <span>Description</span>
          <input
            data-autofocus value={description} onChange={(e) => setDescription(e.target.value)}
            aria-invalid={checked && !!descriptionError}
            aria-describedby={checked && descriptionError ? 'description-error' : undefined}
            placeholder="e.g. Uber ride" autoComplete="off"
          />
        </label>
        {checked && descriptionError && <p className="field-error" id="description-error">{descriptionError}</p>}
        <label className="field">
          <span>Amount (₹)</span>
          <input
            value={amount} onChange={(e) => setAmount(e.target.value)} inputMode="decimal"
            aria-invalid={checked && !!moneyError}
            aria-describedby={checked && moneyError ? 'amount-error' : undefined}
            placeholder="0.00" autoComplete="off"
          />
        </label>
        {checked && moneyError && <p className="field-error" id="amount-error">{moneyError}</p>}
        <p className="hint">The category is assigned automatically. You can change it afterwards.</p>
        {failure?.status === 409 ? (
          <div className="alert" role="alert">
            <strong>Duplicate transaction not saved</strong>
            <p>
              An identical transaction was recorded {failure.windowSeconds
                ? `within the last ${failure.windowSeconds} seconds` : 'a moment ago'}. No second copy was created.
            </p>
          </div>
        ) : failure && (
          <div className="alert" role="alert">
            <strong>Not saved</strong>
            <p>{writeErrorText(failure)}</p>
            {failure.details.length > 0 && <ul>{failure.details.map((d) => <li key={d}>{d}</li>)}</ul>}
          </div>
        )}
        <div className="modal-actions">
          <button type="button" className="button" onClick={onClose} disabled={create.isPending}>Cancel</button>
          <button type="submit" className="button primary" disabled={create.isPending}>
            {create.isPending ? 'Saving…' : 'Save transaction'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
