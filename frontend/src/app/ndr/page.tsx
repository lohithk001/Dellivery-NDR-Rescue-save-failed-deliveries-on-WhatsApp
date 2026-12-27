"use client";

import { useState } from "react";
import { AppShell, SyncButton } from "@/components/AppShell";
import { ShipmentsTable } from "@/components/ShipmentsTable";
import { api } from "@/lib/api";

export default function NDRManagementPage() {
  const [polling, setPolling] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);

  const handleSync = async () => {
    setPolling(true);
    setNotice(null);
    try {
      const res = await api.pollTms();
      setNotice(
        res.status === "OK"
          ? `Synced ${res.ingested} new shipments.`
          : res.error || "Sync failed"
      );
      setRefreshKey((k) => k + 1);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Sync failed");
    } finally {
      setPolling(false);
    }
  };

  return (
    <AppShell title="NDR Management" topAction={<SyncButton polling={polling} onClick={handleSync} />}>
      {notice && (
        <div className="mb-4 px-4 py-2.5 rounded-lg bg-accent-soft text-ink text-[12.5px]">
          {notice}
        </div>
      )}
      <ShipmentsTable showLangFilter refreshKey={refreshKey} />
    </AppShell>
  );
}
