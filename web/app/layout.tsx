import { Markazi_Text, Vazirmatn } from "next/font/google";
import { Header } from "@/components/ui";
import "./globals.css";

// next/font downloads at build time and serves the fonts from our own host (no Google request in the browser).
const body = Vazirmatn({ subsets: ["arabic", "latin"], variable: "--font-body" });
const head = Markazi_Text({ subsets: ["arabic", "latin"], variable: "--font-head" });

export const metadata = { title: "نورآموز" };
export const viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fa" dir="rtl" className={`${body.variable} ${head.variable}`} suppressHydrationWarning>
      <body>
        <Header />
        {children}
      </body>
    </html>
  );
}
