"use client";

import { useEffect, useState } from "react";
import { Copy, ShieldCheck } from "lucide-react";

import { AccessKeyItem, apiRequest, BucketItem, getStoredToken, ResticBundle } from "@/lib/api";

export default function BackupPage() {
  const [buckets, setBuckets] = useState<BucketItem[]>([]);
  const [keys, setKeys] = useState<AccessKeyItem[]>([]);
  const [selectedBucket, setSelectedBucket] = useState("");
  const [selectedKey, setSelectedKey] = useState("SKJ_CLIENT_KEY");
  const [bundle, setBundle] = useState<ResticBundle | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!getStoredToken()) return;
    Promise.all([
      apiRequest<BucketItem[]>("/api/v1/buckets"),
      apiRequest<AccessKeyItem[]>("/api/v1/keys"),
    ])
      .then(([b, k]) => {
        setBuckets(b);
        setKeys(k.filter((item) => !item.is_revoked));
        if (b.length > 0) setSelectedBucket(b[0].name);
        if (k.length > 0) setSelectedKey(k[0].access_key_id);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!selectedBucket) return;
    apiRequest<ResticBundle>(
      `/api/v1/backup/restic-config/${selectedBucket}?access_key_id=${encodeURIComponent(selectedKey)}`
    )
      .then(setBundle)
      .catch((err: Error) => setError(err.message));
  }, [selectedBucket, selectedKey]);

  function copyBlock(label: string, text: string) {
    navigator.clipboard.writeText(text);
    setCopied(label);
    setTimeout(() => setCopied(null), 2000);
  }

  return (
    <div className="space-y-6">
      <header className="border-b border-slate-200 pb-4">
        <h1 className="text-2xl font-semibold text-slate-900">Automated Backup Restic (Zero-Knowledge AES-256)</h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Enkripsi sisi klien dan deduplikasi inkremental menuju bucket Object Lock WORM (retensi 14 harian / 4 mingguan).
        </p>
      </header>

      {error && <div className="p-3 rounded bg-rose-50 border border-rose-200 text-rose-800 text-sm">{error}</div>}

      <div className="p-4 rounded-lg bg-white border border-slate-200 grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Bucket Tujuan Backup</label>
          <select
            value={selectedBucket}
            onChange={(e) => setSelectedBucket(e.target.value)}
            className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white font-mono"
          >
            {buckets.length === 0 ? <option value="">Belum ada bucket</option> : null}
            {buckets.map((b) => (
              <option key={b.id} value={b.name}>
                {b.name} {b.object_lock_enabled ? "(WORM)" : ""}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Access Key Klien</label>
          <select
            value={selectedKey}
            onChange={(e) => setSelectedKey(e.target.value)}
            className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white font-mono"
          >
            <option value="SKJ_CLIENT_KEY">SKJ_CLIENT_KEY (Placeholder)</option>
            {keys.map((k) => (
              <option key={k.id} value={k.access_key_id}>
                {k.access_key_id} ({k.label})
              </option>
            ))}
          </select>
        </div>
      </div>

      {bundle && (
        <div className="space-y-4">
          {[
            { title: "Perintah Zsh Inisialisasi & Backup Harian", key: "zsh", body: bundle.zsh_commands },
            { title: "Verifikasi Restore & Checksum SHA-256", key: "verify", body: bundle.restore_verify_commands },
            { title: "systemd Service (/etc/systemd/system/monggo-restic-backup.service)", key: "svc", body: bundle.systemd_service },
            { title: "systemd Timer (/etc/systemd/system/monggo-restic-backup.timer)", key: "tmr", body: bundle.systemd_timer },
          ].map((block) => (
            <div key={block.key} className="bg-white border border-slate-200 rounded-lg overflow-hidden">
              <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                <span className="text-sm font-medium text-slate-800 flex items-center gap-1.5">
                  <ShieldCheck className="h-4 w-4 text-teal-700" />
                  {block.title}
                </span>
                <button
                  type="button"
                  onClick={() => copyBlock(block.key, block.body)}
                  className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded border border-slate-300 hover:bg-slate-100"
                >
                  <Copy className="h-3.5 w-3.5" />
                  {copied === block.key ? "Disalin" : "Salin"}
                </button>
              </div>
              <pre className="p-4 text-xs bg-slate-950 text-slate-100 overflow-x-auto">{block.body}</pre>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
