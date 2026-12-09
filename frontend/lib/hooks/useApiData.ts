"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiError } from "@/lib/api/client";

export interface ApiData<T> {
  data: T | undefined;
  error: ApiError | null;
  loading: boolean;
  /** Fetch again, keeping the current data visible until the new data arrives. */
  reload: () => void;
}

function asApiError(error: unknown): ApiError {
  return error instanceof ApiError ? error : new ApiError(0, "Something went wrong while loading data.");
}

/**
 * Load data once on mount (and on reload). `loader` must be a stable function,
 * such as one of the *Api.list methods. In-flight requests are cancelled on
 * unmount and when a reload starts.
 */
export function useApiData<T>(loader: (signal: AbortSignal) => Promise<T>): ApiData<T> {
  const [state, setState] = useState<{ data: T | undefined; error: ApiError | null; loading: boolean }>({
    data: undefined,
    error: null,
    loading: true,
  });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    loader(controller.signal).then(
      (data) => setState({ data, error: null, loading: false }),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        setState((previous) => ({ data: previous.data, error: asApiError(error), loading: false }));
      },
    );
    return () => controller.abort();
  }, [loader, version]);

  const reload = useCallback(() => {
    setState((previous) => ({ ...previous, loading: true }));
    setVersion((n) => n + 1);
  }, []);

  return { ...state, reload };
}
