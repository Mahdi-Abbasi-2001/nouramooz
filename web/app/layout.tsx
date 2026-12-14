import { Markazi_Text, Vazirmatn } from "next/font/google";
import { Header } from "@/components/ui";
import "./globals.css";

// next/font downloads at build time and serves the fonts from our own host (no Google request in the browser).
const body = Vazirmatn({ subsets: ["arabic", "latin"], variable: "--font-body" });
const head = Markazi_Text({ subsets: ["arabic", "latin"], variable: "--font-head" });

export const metadata = { title: "نورآموز", manifest: "/manifest.webmanifest", icons: { icon: "/icon-192.png", apple: "/icon-192.png" } };
export const viewport = { width: "device-width", initialScale: 1, themeColor: "#3c96c8" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fa" dir="rtl" className={`${body.variable} ${head.variable}`} suppressHydrationWarning>
      <body>
        <a className="skip" href="#content">رفتن به متن اصلی</a>
        <Header />
        <div id="content" tabIndex={-1}>{children}</div>
      </body>
    </html>
  );
}
