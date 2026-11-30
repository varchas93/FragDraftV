import type { Metadata } from "next";
import "./globals.css";
import RealtimeRefresh from "../components/realtime-refresh";

export const metadata: Metadata = { title: "Frag Draft V", description: "BGMI fantasy tournament arena" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body><RealtimeRefresh /><a className="global-home" href="/dashboard" aria-label="Go to dashboard" title="Dashboard">⌂</a>{children}</body></html>;
}
