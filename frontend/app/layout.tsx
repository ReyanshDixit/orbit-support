import type { Metadata } from "next";
import { DM_Sans, Figtree } from "next/font/google";
import { Shell } from "@/components/Shell";
import "./globals.css";

const figtree = Figtree({ subsets: ["latin"], variable: "--font-figtree" });
const dmSans = DM_Sans({ subsets: ["latin"], variable: "--font-dm" });

export const metadata: Metadata = {
  title: "AI Fieldbook",
  description: "Lessons, projects, and grounded help for college workspaces.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className={`${figtree.variable} ${dmSans.variable}`}>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
