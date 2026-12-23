import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach } from 'vitest'
import { resetStore } from '../store'

beforeEach(() => { resetStore(); location.hash = '' })
afterEach(cleanup)
window.scrollTo = () => undefined
Object.defineProperty(HTMLMediaElement.prototype, 'pause', { value() {}, configurable: true })
