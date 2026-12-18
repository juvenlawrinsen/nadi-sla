import type { Metadata } from "next";
import { IBM_Plex_Sans, IBM_Plex_Mono } from "next/font/google";
import TopNav from "@/components/TopNav";
import { api } from "@/lib/api";
import "./globals.css";

const sans = IBM_Plex_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-sans",
});
const mono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-mono" });
export const metadata: Metadata = {
  title: { default: "Nadi | Service overview", template: "%s | Nadi" },
  description: "Network latency, uptime and service incidents from Nadi probes.",
};
export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const { data } = await api.health();
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`}>
      <body className="font-sans antialiased">
        <a className="skip" href="#main">
          Skip to content
        </a>
        <TopNav health={data} initialTime={Date.now()} />
        <main id="main" className="shell">
          {children}
        </main>
      </body>
    </html>
  );
}
