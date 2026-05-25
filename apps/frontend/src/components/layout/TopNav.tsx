"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"

import { getUserContext } from "@/lib/auth"
import { logout } from "@/services/auth"
import type { UserContext } from "@/types"
import { cn } from "@/lib/utils"

export function TopNav() {
  const router = useRouter()
  const pathname = usePathname()
  const [user, setUser] = useState<UserContext | null>(null)

  useEffect(() => {
    setUser(getUserContext())
  }, [])

  const handleLogout = () => {
    logout()
    router.push("/login")
  }

  const isActive = useCallback(
    (href: string) => pathname?.startsWith(href),
    [pathname],
  )
  const links = useMemo(
    () => [
      {
        href: "/student/documents",
        label: "Hồ sơ của tôi",
        icon: "folder_managed",
        active:
          isActive("/student/documents") || isActive("/student/documents/"),
      },
      {
        href: "/student/chatbot",
        label: "Trợ lý AI",
        icon: "support_agent",
        active: isActive("/student/chatbot"),
      },
      {
        href: "/student/upload",
        label: "Nộp đơn mới",
        icon: "edit_document",
        active: isActive("/student/upload") || isActive("/student/e-forms"),
      },
    ],
    [isActive],
  )

  const displayName =
    user?.full_name?.trim() ||
    user?.email?.split("@")[0] ||
    "Sinh viên"
  const initials =
    displayName
      .split(" ")
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase())
      .join("") || "SV"

  return (
    <header className="sticky top-0 z-50 border-b border-white/60 bg-white/84 backdrop-blur-2xl">
      <nav className="mx-auto grid w-full max-w-screen-xl grid-cols-[auto_1fr_auto] items-center gap-3 px-4 py-3 sm:px-6">
        <Link href="/student/documents" className="flex min-w-0 shrink-0 items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[linear-gradient(135deg,#003669,#134d8b)] shadow-[0_18px_38px_-28px_rgba(0,54,105,0.7)]">
            <span className="material-symbols-outlined text-[20px] text-on-primary">
              account_balance
            </span>
          </div>
          <div className="hidden min-w-0 sm:block">
            <p className="truncate font-headline text-[17px] font-black tracking-[-0.03em] text-primary">
              The Digital Chancellor
            </p>
          </div>
        </Link>

        <div className="flex min-w-0 items-center justify-center gap-2 overflow-x-auto">
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className={cn(
                "inline-flex shrink-0 items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold transition-all duration-200",
                link.active
                  ? "bg-primary text-on-primary shadow-[0_16px_34px_-26px_rgba(0,54,105,0.72)]"
                  : "bg-surface-container-low text-on-surface-variant hover:text-on-surface",
              )}
            >
              <span className="material-symbols-outlined text-[18px]">{link.icon}</span>
              {link.label}
            </Link>
          ))}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <div className="hidden items-center gap-2 rounded-full bg-surface-container-low px-2.5 py-2 sm:inline-flex">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-white text-xs font-bold text-primary">
              {initials}
            </div>
            <span className="pr-2 text-sm font-medium text-on-surface">
              {displayName}
            </span>
          </div>

          <button
            onClick={handleLogout}
            className="inline-flex h-10 w-10 items-center justify-center rounded-2xl text-on-surface-variant transition-all duration-200 hover:bg-surface-container-low hover:text-on-surface"
            aria-label="Đăng xuất"
          >
            <span className="material-symbols-outlined text-[18px]">logout</span>
          </button>
        </div>
      </nav>
    </header>
  )
}
