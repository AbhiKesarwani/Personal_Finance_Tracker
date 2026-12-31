import { isAxiosError } from 'axios'
import { API_BASE_URL } from './client'

export interface ApiError {
  status: number | null // null: no response arrived
  code: string
  message: string
  details: string[]
  windowSeconds?: number // duplicate rejections: the configured window
}

export function parseError(error: unknown): ApiError {
  if (!isAxiosError(error)) {
    return { status: null, code: 'UNKNOWN', message: 'Something went wrong.', details: [] }
  }
  const response = error.response
  if (!response) {
    const timedOut = error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT'
    return {
      status: null,
      code: timedOut ? 'TIMEOUT' : 'NETWORK_ERROR',
      message: timedOut
        ? `The API at ${API_BASE_URL} did not answer in time.`
        : `Cannot reach the FinTrack API at ${API_BASE_URL}.`,
      details: [],
    }
  }
  const body = response.data as { code?: unknown; message?: unknown; details?: { errors?: unknown; window_seconds?: unknown } } | undefined
  const errors = Array.isArray(body?.details?.errors) ? body.details.errors : []
  const window = body?.details?.window_seconds
  return {
    status: response.status,
    windowSeconds: typeof window === 'number' ? window : undefined,
    code: typeof body?.code === 'string' ? body.code : 'HTTP_ERROR',
    message: typeof body?.message === 'string' ? body.message : `The API returned HTTP ${response.status}.`,
    details: errors.flatMap((item: { field?: string; message?: string }) =>
      item?.message ? [`${(item.field ?? '').replace(/^(body|query|path)\./, '')}: ${item.message}`] : []),
  }
}

/** For writes: without a response, the server may still have applied the change. */
export function writeErrorText(error: ApiError): string {
  if (error.status === null) {
    return `${error.message} The change may or may not have been saved: check the list before retrying.`
  }
  if (error.code === 'DATABASE_BUSY') return `${error.message}. Nothing was changed.`
  return error.message
}
