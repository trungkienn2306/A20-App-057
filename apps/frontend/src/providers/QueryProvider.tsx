"use client";

/**
 * TanStack Query provider — wraps the app tree.
 * Retry: 1 attempt for 4xx, 2 for others.
 * Stale time: 60 seconds (appropriate for document lists).
 *
 * Toaster is rendered here (inside a "use client" boundary) so it never
 * appears in the SSR-rendered HTML and does not cause hydration mismatches.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { Toaster } from "react-hot-toast";
import { ApiError } from "@/lib/api-client";

function makeQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 60_000,
        retry: (failureCount, error) => {
          // Don't retry on 4xx client errors
          if (error instanceof ApiError && error.statusCode < 500) return false;
          return failureCount < 2;
        },
      },
      mutations: {
        retry: false,
      },
    },
  });
}

export function QueryProvider({ children }: { children: React.ReactNode }) {
  // Stable reference across renders — avoids creating new client on every render
  const [queryClient] = useState(() => makeQueryClient());

  return (
    <QueryClientProvider client={queryClient}>
      {children}
      <Toaster position="top-right" />
    </QueryClientProvider>
  );
}
