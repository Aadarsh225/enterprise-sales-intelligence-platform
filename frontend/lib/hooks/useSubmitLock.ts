"use client";

import { useCallback, useRef, useState } from "react";

/**
 * Guards a pending request against duplicate submissions.
 *
 * React state alone is not enough: several clicks or Enter presses delivered in
 * the same tick all read the same stale `pending === false`. The ref is updated
 * synchronously, so only the first `acquire()` succeeds until `release()`.
 */
export function useSubmitLock() {
  const locked = useRef(false);
  const [pending, setPending] = useState(false);

  const acquire = useCallback(() => {
    if (locked.current) return false;
    locked.current = true;
    setPending(true);
    return true;
  }, []);

  const release = useCallback(() => {
    locked.current = false;
    setPending(false);
  }, []);

  return { pending, acquire, release };
}
