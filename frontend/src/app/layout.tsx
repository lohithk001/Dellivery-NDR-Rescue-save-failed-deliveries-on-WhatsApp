import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Dellivery Rescue OS",
  description:
    "COD non-delivery recovery platform with multilingual chat, explicit state machine, and idempotent TMS write-back.",
  icons: {
    icon: [
      { url: "/favicon.ico", sizes: "any" },
      { url: "/icon.png", type: "image/png", sizes: "192x192" },
    ],
    apple: "/apple-icon.png",
  },
  openGraph: {
    title: "Dellivery Rescue OS",
    description:
      "Save failed COD deliveries on chat in English, Hindi, Hinglish, and Tamil with idempotent TMS write-back.",
    images: [{ url: "/brand-banner.png", width: 1200, height: 340, alt: "Dellivery Rescue OS" }],
  },
  twitter: {
    card: "summary_large_image",
    title: "Dellivery Rescue OS",
    description:
      "Multilingual COD NDR recovery console with idempotent TMS integration.",
    images: ["/brand-banner.png"],
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-canvas text-ink">{children}</body>
    </html>
  );
}
