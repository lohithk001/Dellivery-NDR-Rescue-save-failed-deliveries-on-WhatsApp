import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Dellivery Rescue — NDR Operations",
  description: "COD delivery recovery console with multilingual outreach and idempotent TMS write-back.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#FAFAFA] text-zinc-900">{children}</body>
    </html>
  );
}
