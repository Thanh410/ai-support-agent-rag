import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NovaTech AI Support Agent & RAG Knowledge Base",
  description:
    "Production-ready AI Customer Support Agent with RAG Knowledge Base, verifiable citations, tool calling, multi-turn sessions, human handoff, and RAG evaluation.",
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
