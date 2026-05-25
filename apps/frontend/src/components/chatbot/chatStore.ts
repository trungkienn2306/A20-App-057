"use client";

/**
 * chatStore — global chatbot UI state.
 *
 * Holds the user-selected locale (vi/en) so it can be shared between the
 * ChatWindow header toggle and useChatWebSocket (which sends `locale` on
 * every chat request). Persisted to localStorage so the choice survives
 * page reloads.
 */

import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";

export type ChatLocale = "vi" | "en";

interface ChatStoreState {
  locale: ChatLocale;
  setLocale: (locale: ChatLocale) => void;
}

const noopStorage = {
  getItem: () => null,
  setItem: () => undefined,
  removeItem: () => undefined,
};

export const useChatStore = create<ChatStoreState>()(
  persist(
    (set) => ({
      locale: "vi",
      setLocale: (locale: ChatLocale) => set({ locale }),
    }),
    {
      name: "acwf_chat_locale",
      storage: createJSONStorage(() =>
        typeof window !== "undefined" ? window.localStorage : noopStorage,
      ),
    },
  ),
);
