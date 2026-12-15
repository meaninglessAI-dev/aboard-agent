import type { ReactNode } from "react";

import "./globals.css";

export const metadata = {
  title: "Aboard Agent",
  description: "Get your life aboard — open-source personal agent with a real dashboard.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
