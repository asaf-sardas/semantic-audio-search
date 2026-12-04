// Uses vitest globals only (see vite.config.ts): importing 'vitest' here can load a second
// copy of it on Windows.
import * as matchers from '@testing-library/jest-dom/matchers'
import { cleanup } from '@testing-library/react'

expect.extend(matchers)

afterEach(() => {
  cleanup()
  localStorage.clear()
})
