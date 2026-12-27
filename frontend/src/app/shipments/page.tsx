"use client";

import { AppShell } from "@/components/AppShell";
import { ShipmentsTable } from "@/components/ShipmentsTable";

export default function ShipmentsListPage() {
  return (
    <AppShell title="Shipments">
      <ShipmentsTable showLangFilter={false} />
    </AppShell>
  );
}
