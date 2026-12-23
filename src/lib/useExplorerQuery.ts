'use client'

import { useSearchParams } from 'next/navigation'
import { useSyncExternalStore } from 'react'

const subscribe = () => () => {}
const browser = () => true
const server = () => false

/** Static HTML has no query. Read share links after hydration, then follow Next's history updates. */
export function useExplorerQuery() {
  const params = useSearchParams()
  const ready = useSyncExternalStore(subscribe, browser, server)
  return ready ? params : null
}
