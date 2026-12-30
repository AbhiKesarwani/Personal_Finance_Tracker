import { useState, type FormEvent } from 'react'
import { parseError, writeErrorText } from '../api/errors'
import { useDeleteTransaction, useReclassify } from '../hooks/queries'
import type { Transaction } from '../types/api'
import { CATEGORIES } from '../utils/categories'
import { formatINR } from '../utils/money'
import { Modal } from './Modal'

interface Props {
  transaction: Transaction
  onClose: () => void
  onDone: (message: string) => void
}

const Failure = ({ error }: { error: unknown }) =>
  error ? <p className="alert" role="alert">{writeErrorText(parseError(error))}</p> : null

export function ReclassifyDialog({ transaction, onClose, onDone }: Props) {
  const [category, setCategory] = useState(transaction.category)
  const reclassify = useReclassify()
  const options = CATEGORIES[transaction.transaction_type]

  function submit(event: FormEvent) {
    event.preventDefault()
    reclassify.mutate(
      { id: transaction.id, category },
      { onSuccess: (updated) => onDone(`Category set to ${updated.category} (manual).`) },
    )
  }

  return (
    <Modal title="Change category" onClose={onClose} busy={reclassify.isPending}>
      <dl className="facts">
        <dt>Description</dt><dd>{transaction.description}</dd>
        <dt>Current category</dt><dd>{transaction.category}</dd>
        <dt>Type</dt><dd>{transaction.transaction_type === 'income' ? 'Income' : 'Expense'}</dd>
      </dl>
      <form onSubmit={submit}>
        <label className="field">
          <span>New category</span>
          <select data-autofocus value={category} onChange={(e) => setCategory(e.target.value)}>
            {!options.includes(category) && <option value={category} disabled>{category}</option>}
            {options.map((option) => <option key={option}>{option}</option>)}
          </select>
        </label>
        <Failure error={reclassify.error} />
        <div className="modal-actions">
          <button type="button" className="button" onClick={onClose} disabled={reclassify.isPending}>Cancel</button>
          <button type="submit" className="button primary" disabled={reclassify.isPending || !options.includes(category)}>
            {reclassify.isPending ? 'Saving…' : 'Save category'}
          </button>
        </div>
      </form>
    </Modal>
  )
}

export function DeleteDialog({ transaction, onClose, onDone }: Props) {
  const remove = useDeleteTransaction()
  return (
    <Modal title="Delete transaction?" onClose={onClose} busy={remove.isPending}>
      <p><strong>{transaction.description}</strong> — {formatINR(transaction.amount)}{' '}
        ({transaction.transaction_type}). This cannot be undone.</p>
      <Failure error={remove.error} />
      <div className="modal-actions">
        <button type="button" className="button" data-autofocus onClick={onClose} disabled={remove.isPending}>Cancel</button>
        <button
          type="button" className="button danger" disabled={remove.isPending}
          onClick={() => remove.mutate(transaction.id, { onSuccess: () => onDone('Transaction deleted.') })}
        >
          {remove.isPending ? 'Deleting…' : 'Delete'}
        </button>
      </div>
    </Modal>
  )
}
