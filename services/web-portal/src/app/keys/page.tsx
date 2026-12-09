"use client";

import { FormEvent, useEffect, useState } from "react";
import { KeyRound, ShieldOff } from "lucide-react";

import { AccessKeyItem, apiRequest, getStoredToken } from "@/lib/api";

export default function KeysPage() {
  const [keys, setKeys] = useState<AccessKeyItem[]>([]);
  const [label, setLabel] = useState("");
  const [scope, setScope] = useState<"readwrite" | "readonly" | "backup-append-only">("backup-append-only");
  const [days, setDays] = useState(90);
  const [newSecret, setNewSecret] = useState<{ keyId: string; secret: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadKeys() {
    if (!getStoredToken()) return;
    try {
      const data = await apiRequest<AccessKeyItem[]>("/api/v1/keys");
      setKeys(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat daftar key.");
    }
  }

  useEffect(() => {
    loadKeys();
  }, []);

  async function handleCreateKey(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setNewSecret(null);
    try {
      const created = await apiRequest<AccessKeyItem>("/api/v1/keys", {
        method: "POST",
        body: JSON.stringify({ label, policy_scope: scope, expires_in_days: days }),
      });
      if (created.secret_access_key) {
        setNewSecret({ keyId: created.access_key_id, secret: created.secret_access_key });
      }
      setLabel("");
      await loadKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menerbitkan S3 key.");
    }
  }

  async function handleRevoke(id: number) {
    setError(null);
    try {
      await apiRequest<AccessKeyItem>(`/api/v1/keys/${id}/revoke`, { method: "POST" });
      await loadKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mencabut key.");
    }
  }

  return (
    <div className="space-y-6">
      <header className="border-b border-slate-200 pb-4">
        <h1 className="text-2xl font-semibold text-slate-900">S3 Access Keys (Least-Privilege IAM)</h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Terbitkan kredensial AWS Signature v4 dengan masa berlaku terbatas dan pencabutan instan.
        </p>
      </header>

      {error && <div className="p-3 rounded bg-rose-50 border border-rose-200 text-rose-800 text-sm">{error}</div>}

      {newSecret && (
        <div className="p-4 rounded-lg bg-amber-50 border border-amber-300 space-y-1.5 text-sm">
          <p className="font-semibold text-amber-950">Simpan Secret Access Key sekarang — tidak akan ditampilkan lagi:</p>
          <p className="font-mono text-xs text-slate-900">AWS_ACCESS_KEY_ID={newSecret.keyId}</p>
          <p className="font-mono text-xs text-slate-900 break-all">AWS_SECRET_ACCESS_KEY={newSecret.secret}</p>
        </div>
      )}

      <form onSubmit={handleCreateKey} className="p-4 rounded-lg bg-white border border-slate-200 grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Label Perangkat / Aplikasi</label>
          <input
            type="text"
            required
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Restic Server UMKM"
            className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Policy Scope</label>
          <select
            value={scope}
            onChange={(e) => setScope(e.target.value as typeof scope)}
            className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm bg-white"
          >
            <option value="backup-append-only">backup-append-only</option>
            <option value="readwrite">readwrite</option>
            <option value="readonly">readonly</option>
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Masa Berlaku (Hari)</label>
          <input
            type="number"
            min={1}
            max={365}
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm tabular-nums"
          />
        </div>
        <button
          type="submit"
          className="flex items-center justify-center gap-1.5 px-4 py-2 rounded-md bg-teal-700 hover:bg-teal-800 text-white text-sm font-medium"
        >
          <KeyRound className="h-4 w-4" /> Terbitkan Key
        </button>
      </form>

      <div className="bg-white border border-slate-200 rounded-lg overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
            <tr>
              <th className="px-4 py-2.5">Access Key ID</th>
              <th className="px-4 py-2.5">Label</th>
              <th className="px-4 py-2.5">Scope</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5 text-right">Aksi</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {keys.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                  Belum ada S3 access key.
                </td>
              </tr>
            ) : (
              keys.map((k) => (
                <tr key={k.id}>
                  <td className="px-4 py-2.5 font-mono text-xs">{k.access_key_id}</td>
                  <td className="px-4 py-2.5">{k.label}</td>
                  <td className="px-4 py-2.5 font-mono text-xs">{k.policy_scope}</td>
                  <td className="px-4 py-2.5">
                    {k.is_revoked ? (
                      <span className="text-xs px-2 py-0.5 rounded bg-rose-100 text-rose-800">Dicabut</span>
                    ) : (
                      <span className="text-xs px-2 py-0.5 rounded bg-emerald-100 text-emerald-800">Aktif</span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    {!k.is_revoked && (
                      <button
                        type="button"
                        onClick={() => handleRevoke(k.id)}
                        className="inline-flex items-center gap-1 text-xs text-rose-700 hover:underline"
                      >
                        <ShieldOff className="h-3.5 w-3.5" /> Cabut Instan
                      </button>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
