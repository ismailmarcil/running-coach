import type { Metadata } from "next";
import { Inter } from "next/font/google";

import { DEFAULT_LOCALE } from "@/config";
import { getT } from "@/i18n/server";

import "./globals.css";

// Inter, weights 400 and 500 only (design.md §3). Downloaded at build time and served by
// the app: no request to Google when a page is displayed. Exposed as --font-inter,
// which globals.css turns into the default font (font-sans).
const inter = Inter({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-inter" });

const t = getT();

// Browser tab title.
export const metadata: Metadata = {
  title: t("app.name"),
};

/** Shell shared by every page: <html>, <body>, font and global styles. */
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang={DEFAULT_LOCALE} className={inter.variable}>
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}
