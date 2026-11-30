import type { Metadata } from "next";
import "./globals.css";
import RealtimeRefresh from "../components/realtime-refresh";

export const metadata: Metadata = { title: "Frag Draft V", description: "BGMI fantasy tournament arena" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body><RealtimeRefresh /><a className="global-profile" href="/dashboard" aria-label="Open dashboard"><span>V</span><strong>Varchas</strong><small>⌄</small></a>{children}</body></html>;
}
