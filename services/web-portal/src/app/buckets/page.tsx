"use client";

import { FormEvent, useEffect, useState } from "react";
import { Download, Lock, Plus, ShieldAlert, Trash2, Upload } from "lucide-react";

import { API_BASE, apiRequest, BucketItem, getStoredToken, ObjectEntry } from "@/lib/api";
import { formatBytes } from "@/lib/format";

export default function BucketsPage() {
  const [buckets, setBuckets] = useState<BucketItem[]>([]);
  const [selectedBucket, setSelectedBucket] = useState<string | null>(null);
  const [objects, setObjects] = useState<ObjectEntry[]>([]);
  const [name, setName] = useState("");
  const [quotaGb, setQuotaGb] = useState(250);
  const [wormEnabled, setWormEnabled] = useState(true);
  const [retentionDays, setRetentionDays] = useState(30);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function loadBuckets() {
    if (!getStoredToken()) return;
    try {
      const data = await apiRequest<BucketItem[]>("/api/v1/buckets");
      setBuckets(data);
      if (data.length > 0 && !selectedBucket) {
        setSelectedBucket(data[0].name);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal memuat bucket.");
    }
  }

  async function loadObjects(bucketName: string) {
    try {
      const data = await apiRequest<ObjectEntry[]>(`/api/v1/buckets/${bucketName}/objects`);
      setObjects(data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal memuat objek.");
    }
  }

  useEffect(() => {
    loadBuckets();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (selectedBucket) {
      loadObjects(selectedBucket);
    }
  }, [selectedBucket]);

  async function handleCreateBucket(event: FormEvent) {
    event.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await apiRequest<BucketItem>("/api/v1/buckets", {
        method: "POST",
        body: JSON.stringify({
          name,
          quota_gb: quotaGb,
          object_lock_enabled: wormEnabled,
          retention_mode: "GOVERNANCE",
          retention_days: retentionDays,
        }),
      });
      setName("");
      setStatusMsg("Bucket berhasil dibuat dengan kebijakan kuota & WORM.");
      await loadBuckets();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal membuat bucket.");
    }
  }

  async function handleUpload(file: File | undefined) {
    if (!file || !selectedBucket) return;
    setErrorMsg(null);
    setStatusMsg(null);
    const formData = new FormData();
    formData.append("file", file);
    try {
      await apiRequest<ObjectEntry>(`/api/v1/buckets/${selectedBucket}/objects`, {
        method: "POST",
        body: formData,
      });
      setStatusMsg(`Objek ${file.name} berhasil diunggah.`);
      await Promise.all([loadBuckets(), loadObjects(selectedBucket)]);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gagal mengunggah objek.");
    }
  }

  async function handleDeleteObject(objectKey: string) {
    if (!selectedBucket) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await apiRequest<void>(`/api/v1/buckets/${selectedBucket}/objects/${encodeURIComponent(objectKey)}`, {
        method: "DELETE",
      });
      setStatusMsg(`Objek ${objectKey} dihapus.`);
      await loadObjects(selectedBucket);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Penghapusan ditolak.");
    }
  }

  async function handleDownload(objectKey: string) {
    if (!selectedBucket) return;
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/api/v1/buckets/${selectedBucket}/objects/${encodeURIComponent(objectKey)}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      setErrorMsg("Gagal mengunduh objek.");
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = objectKey;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-6">
      <header className="border-b border-slate-200 pb-4">
        <h1 className="text-2xl font-semibold text-slate-900">Buckets & Object Lock (WORM)</h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Kelola bucket S3 dengan proteksi anti-ransomware Write-Once-Read-Many dan penegakan kuota.
        </p>
      </header>

      {errorMsg && (
        <div className="p-3 rounded bg-rose-50 border border-rose-200 text-rose-800 text-sm flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}
      {statusMsg && (
        <div className="p-3 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm">
          {statusMsg}
        </div>
      )}

      <form onSubmit={handleCreateBucket} className="p-4 rounded-lg bg-white border border-slate-200 grid grid-cols-1 md:grid-cols-5 gap-3 items-end">
        <div className="md:col-span-2">
          <label className="block text-xs font-medium text-slate-600 mb-1">Nama Bucket (huruf kecil & -)</label>
          <input
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="backup-umkm-01"
            className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm font-mono"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Kuota (GB)</label>
          <input
            type="number"
            min={1}
            max={50000}
            value={quotaGb}
            onChange={(e) => setQuotaGb(Number(e.target.value))}
            className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm tabular-nums"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Retensi WORM (Hari)</label>
          <div className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={wormEnabled}
              onChange={(e) => setWormEnabled(e.target.checked)}
              className="h-4 w-4 accent-teal-700"
            />
            <input
              type="number"
              min={1}
              max={3650}
              disabled={!wormEnabled}
              value={retentionDays}
              onChange={(e) => setRetentionDays(Number(e.target.value))}
              className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm tabular-nums disabled:bg-slate-100"
            />
          </div>
        </div>
        <button
          type="submit"
          className="flex items-center justify-center gap-1.5 px-4 py-2 rounded-md bg-teal-700 hover:bg-teal-800 text-white text-sm font-medium"
        >
          <Plus className="h-4 w-4" /> Buat Bucket
        </button>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="bg-white border border-slate-200 rounded-lg divide-y divide-slate-200">
          <div className="px-4 py-3 font-medium text-sm text-slate-700">Daftar Bucket ({buckets.length})</div>
          {buckets.length === 0 ? (
            <p className="p-4 text-sm text-slate-500">Belum ada bucket. Buat bucket pertama di atas.</p>
          ) : (
            buckets.map((bucket) => (
              <button
                key={bucket.id}
                type="button"
                onClick={() => setSelectedBucket(bucket.name)}
                className={`w-full text-left px-4 py-3 text-sm transition-colors ${
                  selectedBucket === bucket.name ? "bg-teal-50 border-l-4 border-teal-700" : "hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono font-medium text-slate-900">{bucket.name}</span>
                  {bucket.object_lock_enabled && (
                    <span className="inline-flex items-center gap-1 text-[11px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 font-medium">
                      <Lock className="h-3 w-3" /> WORM {bucket.retention_days}d
                    </span>
                  )}
                </div>
                <p className="text-xs text-slate-500 mt-1 tabular-nums">
                  {formatBytes(bucket.used_bytes)} / {formatBytes(bucket.quota_bytes)}
                  {bucket.is_frozen ? " · FROZEN" : ""}
                </p>
              </button>
            ))
          )}
        </div>

        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
            <span className="font-medium text-sm text-slate-800">
              Objek pada {selectedBucket ? <code className="font-mono">{selectedBucket}</code> : "—"}
            </span>
            {selectedBucket && (
              <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium cursor-pointer">
                <Upload className="h-3.5 w-3.5" />
                Unggah Objek
                <input
                  type="file"
                  className="hidden"
                  onChange={(e) => handleUpload(e.target.files?.[0])}
                />
              </label>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-2.5">Key</th>
                  <th className="px-4 py-2.5">Ukuran</th>
                  <th className="px-4 py-2.5">Status WORM</th>
                  <th className="px-4 py-2.5 text-right">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {objects.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                      Tidak ada objek di bucket ini.
                    </td>
                  </tr>
                ) : (
                  objects.map((obj) => (
                    <tr key={obj.key}>
                      <td className="px-4 py-2.5 font-mono text-xs">{obj.key}</td>
                      <td className="px-4 py-2.5 tabular-nums">{formatBytes(obj.size_bytes)}</td>
                      <td className="px-4 py-2.5">
                        {obj.worm_locked ? (
                          <span className="text-xs px-2 py-0.5 rounded bg-amber-100 text-amber-900">
                            Locked (WORM)
                          </span>
                        ) : (
                          <span className="text-xs text-slate-500">Standard</span>
                        )}
                      </td>
                      <td className="px-4 py-2.5 text-right space-x-2">
                        <button
                          type="button"
                          onClick={() => handleDownload(obj.key)}
                          className="inline-flex items-center gap-1 text-xs text-teal-700 hover:underline"
                        >
                          <Download className="h-3.5 w-3.5" /> Unduh
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteObject(obj.key)}
                          className="inline-flex items-center gap-1 text-xs text-rose-700 hover:underline"
                        >
                          <Trash2 className="h-3.5 w-3.5" /> Hapus
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
