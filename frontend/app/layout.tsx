import type { Metadata } from "next";
import { Inter } from "next/font/google";

import { AuthGate } from "@/components/auth-gate";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import "./globals.css";

// SF Pro is used on macOS via the system stack; Inter is the closest open fallback elsewhere.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });

export const metadata: Metadata = {
  title: "DropAI – Leitstand",
  description: "Lokales KI-Dropshipping mit Freigabe-Pflicht",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="de" className={`dark ${inter.variable}`}>
      <body>
        <TooltipProvider delayDuration={300}>
          <AuthGate>{children}</AuthGate>
          <Toaster theme="dark" position="bottom-right" richColors closeButton />
        </TooltipProvider>
      </body>
    </html>
  );
}
