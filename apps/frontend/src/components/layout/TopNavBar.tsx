"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { LogOut } from "lucide-react";
import { cn } from "@/lib/cn";
import { getUserContext, clearTokens } from "@/lib/auth";
import type { UserContext, UserRole } from "@/types";
import { NotificationBell } from "./NotificationBell";

// ── Types ─────────────────────────────────────────────────────────────────────

interface NavLink {
  href: string;
  label: string;
}

// ── Nav link maps by role ──────────────────────────────────────────────────────

const ADMIN_LINKS: NavLink[] = [
  { href: "/admin/dashboard", label: "Quản trị viên" },
  { href: "/admin/users", label: "Tài khoản" },
  { href: "/admin/departments", label: "Phòng ban" },
  { href: "/admin/document-types", label: "Loại đơn" },
];

const STAFF_LINKS: NavLink[] = [
  { href: "/staff/dashboard", label: "Hàng đợi" },
  { href: "/staff/review", label: "Lịch sử" },
];

const APPROVER_LINKS: NavLink[] = [
  { href: "/staff/dashboard", label: "Phê duyệt" },
  { href: "/staff/review", label: "Lịch sử" },
];

function getNavLinks(role: UserRole): NavLink[] {
  switch (role) {
    case "ADMIN":
      return ADMIN_LINKS;
    case "STAFF":
      return STAFF_LINKS;
    case "APPROVER":
      return APPROVER_LINKS;
    case "STUDENT":
      return []; // handled by DEV1-MERGE block below
  }
}

// ── Avatar ────────────────────────────────────────────────────────────────────

interface AvatarProps {
  email: string;
}

function Avatar({ email }: AvatarProps) {
  const initial = email.charAt(0).toUpperCase();
  return (
    <div
      className="flex items-center justify-center w-10 h-10 rounded-full select-none font-semibold text-sm bg-primary text-on-primary"
      aria-label={`Người dùng: ${email}`}
    >
      {initial}
    </div>
  );
}

// ── Logo ──────────────────────────────────────────────────────────────────────

function Logo() {
  return (
    <Link
      href="/"
      className="font-headline font-bold text-xl tracking-tight text-primary no-underline hover:no-underline whitespace-nowrap"
    >
      HỒ SƠ HỌC VỤ
    </Link>
  );
}

// ── Nav link item ─────────────────────────────────────────────────────────────

interface NavLinkItemProps {
  href: string;
  label: string;
  isActive: boolean;
}

function NavLinkItem({ href, label, isActive }: NavLinkItemProps) {
  return (
    <Link
      href={href}
      className={cn(
        "font-body text-sm font-semibold no-underline transition-colors whitespace-nowrap",
        isActive
          ? "text-primary border-b-2 border-primary pb-0.5"
          : "text-on-surface-variant hover:text-on-surface"
      )}
    >
      {label}
    </Link>
  );
}

// ── TopNavBar ─────────────────────────────────────────────────────────────────

export function TopNavBar() {
  const pathname = usePathname();
  const [user, setUser] = useState<UserContext | null>(null);

  // Read from sessionStorage only after client mount to avoid SSR mismatch
  useEffect(() => {
    setUser(getUserContext());
  }, []);

  function handleLogout() {
    clearTokens();
    // Redirect handled by middleware / Dev1 auth flow
    window.location.href = "/login";
  }

  const navLinks: NavLink[] = user ? getNavLinks(user.role) : [];

  return (
    <header className="w-full sticky top-0 z-50 bg-surface-container-lowest shadow-ambient backdrop-blur-xl">
      <nav className="flex justify-between items-center w-full px-6 py-4 max-w-screen-xl mx-auto gap-6">
        {/* ── Logo ── */}
        <Logo />

        {/* ── Nav links ── */}
        <div className="flex items-center gap-6 flex-1 justify-center">
          {navLinks.map((link) => (
            <NavLinkItem
              key={link.href}
              href={link.href}
              label={link.label}
              isActive={pathname === link.href || pathname.startsWith(link.href + "/")}
            />
          ))}

          {/* ─── DEV1-MERGE ─────────────────────────────────────────────────────
              Developer 1: add student nav links here for role === 'STUDENT'
              Example: { href: '/student/dashboard', label: 'Trang chủ' }
                       { href: '/student/submit', label: 'Nộp đơn mới' }
                       { href: '/student/applications', label: 'Đơn của tôi' }
              ─────────────────────────────────────────────────────────────────── */}
        </div>

        {/* ── Right: Notification + Avatar + Logout ── */}
        <div className="flex items-center gap-3 flex-shrink-0">
          {user && <Avatar email={user.email} />}
          <NotificationBell />

          <button
            type="button"
            onClick={handleLogout}
            className="btn-ghost flex items-center gap-1.5 text-sm font-body"
            aria-label="Đăng xuất"
          >
            <LogOut size={15} aria-hidden="true" />
            Đăng xuất
          </button>
        </div>
      </nav>
    </header>
  );
}
