"use client"

import { useState } from "react"
import { useRouter } from "next/navigation"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { login } from "@/services/auth"
import { getUserContext } from "@/lib/auth"

const DEMO_ACCOUNTS = [
  {
    label: "Demo Student",
    email: "sv001@student.university.edu.vn",
    password: "Student@123456",
  },
  {
    label: "Demo Staff",
    email: "staff.ctsv@university.edu.vn",
    password: "Staff@123456",
  },
  {
    label: "Demo Approver",
    email: "approver.ctsv@university.edu.vn",
    password: "Approver@123456",
  },
  {
    label: "Demo Admin",
    email: "admin@university.edu.vn",
    password: "Admin@123456",
  },
]

export function LoginForm() {
  const router = useRouter()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      await login({ email, password })
      const user = getUserContext()
      if (user?.role === "ADMIN") {
        router.push("/admin/dashboard")
      } else if (user?.role === "STAFF" || user?.role === "APPROVER") {
        router.push("/staff/dashboard")
      } else {
        router.push("/student/documents")
      }
    } catch {
      setError("Email hoặc mật khẩu không đúng. Vui lòng thử lại.")
    } finally {
      setLoading(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-5" noValidate>
      <div className="space-y-2">
        <p className="text-xs text-on-surface-variant">Đăng nhập nhanh (demo)</p>
        <div className="grid grid-cols-2 gap-2">
          {DEMO_ACCOUNTS.map((account) => (
            <Button
              key={account.label}
              type="button"
              variant="outline"
              size="sm"
              className="justify-start text-xs"
              onClick={() => {
                setEmail(account.email)
                setPassword(account.password)
              }}
            >
              {account.label}
            </Button>
          ))}
        </div>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="email" className="text-on-surface-variant text-sm">Email</Label>
        <Input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="sv@university.edu.vn" required autoComplete="email" />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="password" className="text-on-surface-variant text-sm">Mật khẩu</Label>
        <Input id="password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" required autoComplete="current-password" />
      </div>
      {error && (
        <div className="rounded-lg bg-error-container px-4 py-3">
          <p className="text-sm text-error">{error}</p>
        </div>
      )}
      <Button type="submit" className="w-full" size="lg" disabled={loading}>
        {loading ? <><span className="material-symbols-outlined text-[18px] motion-safe:animate-spin" aria-hidden="true">autorenew</span>Đang đăng nhập…</> : "Đăng nhập"}
      </Button>
    </form>
  )
}
