import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NovaTech AI Support Agent · Live Demo",
  description:
    "Recruiter-ready live demo of NovaTech AI Customer Support Agent & RAG Knowledge Base with HMAC-SHA256 auth, verifiable citations, tool calling, guardrails, human handoff, and Ollama local AI support.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#F7F9FC] text-[#0F172A] antialiased">
        {children}
      </body>
    </html>
  );
}
