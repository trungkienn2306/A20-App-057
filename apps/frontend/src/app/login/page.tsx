import { LoginForm } from "@/components/auth/LoginForm"

export default function LoginPage() {
  return (
    <main className="min-h-screen bg-surface flex items-center justify-center px-4">
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <div className="absolute -top-40 -right-40 w-80 h-80 rounded-full bg-primary/5 blur-3xl" />
        <div className="absolute -bottom-40 -left-40 w-80 h-80 rounded-full bg-secondary/5 blur-3xl" />
      </div>
      <div className="relative w-full max-w-sm">
        <div className="bg-surface-container-lowest/80 backdrop-blur-xl rounded-2xl shadow-ambient-lg p-8">
          <div className="mb-8">
            <h1 className="font-headline text-2xl font-black text-primary-container tracking-tight">The Digital Chancellor</h1>
            <p className="text-sm text-on-surface-variant mt-2">Hệ thống quản lý hồ sơ học thuật</p>
          </div>
          <LoginForm />
        </div>
      </div>
    </main>
  )
}
