import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// jsdom has no modal dialog support.
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.open = true }
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) { this.open = false }
// Recharts measures its container.
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }

afterEach(cleanup)
