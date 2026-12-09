import type { Metadata } from "next";
import "./globals.css";
import { PortalShell } from "@/components/PortalShell";

export const metadata: Metadata = {
  title: "Monggo Simpan — S3 Object Storage & Automated Backup Lab SKJ UGM",
  description:
    "Platform S3-Compatible Object Storage (MinIO EC:4) dan Automated Backup Restic di Data Center Skala Terbatas Lab SKJ DIKE FMIPA UGM.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="id">
      <body>
        <PortalShell>{children}</PortalShell>
      </body>
    </html>
  );
}
