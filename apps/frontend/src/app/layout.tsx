import { Suspense } from "react"
import type { Metadata } from "next"
import { Be_Vietnam_Pro, Noto_Serif } from "next/font/google"
import "./globals.css"

const beVietnamPro = Be_Vietnam_Pro({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-be-vietnam-pro",
  display: "swap",
})

const notoSerif = Noto_Serif({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "700", "900"],
  style: ["normal", "italic"],
  variable: "--font-noto-serif",
  display: "swap",
})

export const metadata: Metadata = {
  title: "AI20K-013 – Academic Document Workflow",
  description: "Academic document workflow management system",
}

import { QueryProvider } from "@/providers/QueryProvider"
import { ChatButton } from "@/components/chatbot"
import { RouteTransitionIndicator } from "@/components/layout/RouteTransitionIndicator"

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="vi" data-scroll-behavior="smooth" className={`${beVietnamPro.variable} ${notoSerif.variable}`}>
      <head />
      <body className="min-h-screen bg-background font-body text-on-background antialiased">
        <QueryProvider>
          <Suspense fallback={null}>
            <RouteTransitionIndicator />
          </Suspense>
          {children}
          <ChatButton />
        </QueryProvider>
      </body>
    </html>
  )
}
