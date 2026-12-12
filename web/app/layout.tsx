export const metadata = { title: "نورآموز" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fa" dir="rtl">
      <body>
        <nav><a href="/">نورآموز</a> | <a href="/review">مرور امروز</a> | <a href="/admin">مدیریت</a></nav>
        <hr />
        {children}
      </body>
    </html>
  );
}
