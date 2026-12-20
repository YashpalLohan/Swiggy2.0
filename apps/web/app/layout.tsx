import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Swiggy Squad",
  description: "Campus group ordering with pooled gate delivery",
  icons: { icon: "/favicon.svg", shortcut: "/favicon.svg", apple: "/favicon.svg" },
};
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
