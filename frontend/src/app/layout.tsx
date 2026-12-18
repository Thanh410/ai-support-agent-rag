import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Support Copilot · AI Customer Support",
  description:
    "Minimalist AI Customer Support Copilot & RAG Knowledge Base with verifiable citations, tool calling, guardrails, and human handoff.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#F9FAFB] text-[#0F172A] antialiased">
        {children}
      </body>
    </html>
  );
}
