import { parseError } from '../api/errors'

export function LoadError({ what, error, stale, onRetry }:
  { what: string; error: unknown; stale: boolean; onRetry: () => void }) {
  const parsed = parseError(error)
  return (
    <div className="alert load-error" role="alert">
      <div>
        <strong>{stale ? `${what} may be out of date` : `${what} could not be loaded`}</strong>
        <p>{parsed.message}{stale && ' Showing the last loaded data.'}</p>
        {parsed.status === null && <p>Start the backend, or set <code>VITE_API_BASE_URL</code> and restart the frontend.</p>}
      </div>
      <button type="button" className="button" onClick={onRetry}>Try again</button>
    </div>
  )
}

export const Loading = ({ what }: { what: string }) => <p className="placeholder" role="status">Loading {what}…</p>
