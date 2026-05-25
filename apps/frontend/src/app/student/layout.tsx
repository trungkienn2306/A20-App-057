"use client"

import { useEffect, useState } from "react"
import { useRouter } from "next/navigation"
import { TopNav } from "@/components/layout/TopNav"
import { getUserContext } from "@/lib/auth"
import type { UserContext } from "@/types"

export default function StudentLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter()
  const [user, setUser] = useState<UserContext | null>(null)
  const [mounted, setMounted] = useState(false)

  useEffect(() => {
    const ctx = getUserContext()
    setUser(ctx)
    setMounted(true)

    if (ctx?.role !== "STUDENT") {
      router.replace("/login")
    }
  }, [router])

  if (!mounted || user?.role !== "STUDENT") return null

  return (
    <div className="min-h-screen bg-surface">
      <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(circle_at_top_left,rgba(0,54,105,0.1),transparent_24%),radial-gradient(circle_at_85%_12%,rgba(19,77,139,0.08),transparent_22%),linear-gradient(180deg,rgba(255,255,255,0),rgba(255,255,255,0.6))]" />
      <TopNav />
      <main className="relative mx-auto max-w-screen-xl px-4 py-8 sm:px-6 lg:py-10">
        {children}
      </main>
    </div>
  )
}
