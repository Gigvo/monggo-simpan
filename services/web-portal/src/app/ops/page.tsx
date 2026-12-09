"use client";

import { useEffect, useState } from "react";
import { Activity, AlertTriangle, ShieldAlert } from "lucide-react";

import { apiRequest, AuditLogItem, getStoredToken } from "@/lib/api";
import { calculatePue, formatBytes } from "@/lib/format";

interface OverviewResponse {
  cluster_health: { backend: string; status: string; buckets_count: number };
  tenants_total: number;
  buckets_total: number;
  total_used_bytes: number;
  sla_matrix: Array<{ parameter: string; lab_skj: string; production: string }>;
}

export default function OpsPage() {
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [itWatts, setItWatts] = useState(1150);
  const [nonItWatts, setNonItWatts] = useState(800);
  const [targetKey, setTargetKey] = useState("");
  const [targetBucket, setTargetBucket] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!getStoredToken()) return;
    Promise.all([
      apiRequest<OverviewResponse>("/api/v1/admin/overview"),
      apiRequest<AuditLogItem[]>("/api/v1/compliance/audit-logs?limit=25"),
    ])
      .then(([ov, al]) => {
        setOverview(ov);
        setLogs(al);
      })
      .catch((e: Error) => setErr(e.message));
  }, []);

  async function handleRevokeKey() {
    if (!targetKey.trim()) return;
    setErr(null);
    setMsg(null);
    try {
      await apiRequest(`/api/v1/admin/containment/revoke-key/${encodeURIComponent(targetKey.trim())}`, {
        method: "POST",
      });
      setMsg(`Access key ${targetKey} berhasil dicabut (NIST SP 800-61 Containment).`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Gagal mencabut key.");
    }
  }

  async function handleFreezeBucket() {
    if (!targetBucket.trim()) return;
    setErr(null);
    setMsg(null);
    try {
      await apiRequest(`/api/v1/admin/containment/freeze-bucket/${encodeURIComponent(targetBucket.trim())}?freeze=true`, {
        method: "POST",
      });
      setMsg(`Bucket ${targetBucket} dibekukan ke mode read-only.`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Gagal membekukan bucket.");
    }
  }

  const pue = calculatePue(itWatts, nonItWatts);

  return (
    <div className="space-y-6">
      <header className="border-b border-slate-200 pb-4">
        <h1 className="text-2xl font-semibold text-slate-900">Lab SKJ Operations, PUE & NIST SP 800-61 Console</h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Pemantauan efisiensi energi (PUE), komitmen SLA, audit log UU PDP, dan isolasi insiden cepat.
        </p>
      </header>

      {err && <div className="p-3 rounded bg-rose-50 border border-rose-200 text-rose-800 text-sm">{err}</div>}
      {msg && <div className="p-3 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm">{msg}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <section className="p-5 rounded-lg bg-white border border-slate-200 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-slate-900 flex items-center gap-2">
              <Activity className="h-4 w-4 text-teal-700" />
              Simulator Efisiensi Energi & PUE (Tabel 5.1)
            </h2>
            <span
              className={`text-xs px-2 py-0.5 rounded font-medium ${
                pue.withinTarget ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-900"
              }`}
            >
              PUE = {pue.pue} {pue.withinTarget ? "(<= 1,50 Target)" : "(Baseline 1,70)"}
            </span>
          </div>

          <div className="space-y-3 text-sm">
            <div>
              <div className="flex justify-between mb-1">
                <span>Beban Daya IT (P_IT)</span>
                <span className="font-mono">{itWatts} W ({pue.btuPerHour} BTU/jam)</span>
              </div>
              <input
                type="range"
                min={600}
                max={2000}
                step={50}
                value={itWatts}
                onChange={(e) => setItWatts(Number(e.target.value))}
                className="w-full accent-teal-700"
              />
            </div>

            <div>
              <div className="flex justify-between mb-1">
                <span>Beban Non-IT (AC + UPS Loss + Lampu)</span>
                <span className="font-mono">{nonItWatts} W (Total: {pue.totalWatts} W)</span>
              </div>
              <input
                type="range"
                min={300}
                max={1400}
                step={25}
                value={nonItWatts}
                onChange={(e) => setNonItWatts(Number(e.target.value))}
                className="w-full accent-teal-700"
              />
            </div>
          </div>
        </section>

        <section className="p-5 rounded-lg bg-white border border-slate-200 space-y-4">
          <h2 className="font-semibold text-slate-900 flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-rose-700" />
            NIST SP 800-61 Tahap 2 — Isolasi Insiden (Admin)
          </h2>
          <div className="space-y-3">
            <div className="flex gap-2">
              <input
                type="text"
                value={targetKey}
                onChange={(e) => setTargetKey(e.target.value)}
                placeholder="Access Key ID (misal SKJ_...)"
                className="flex-1 px-3 py-1.5 border border-slate-300 rounded text-sm font-mono"
              />
              <button
                type="button"
                onClick={handleRevokeKey}
                className="px-3 py-1.5 rounded bg-rose-700 hover:bg-rose-800 text-white text-xs font-medium"
              >
                Cabut Key
              </button>
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                value={targetBucket}
                onChange={(e) => setTargetBucket(e.target.value)}
                placeholder="Nama Bucket (misal backup-umkm-01)"
                className="flex-1 px-3 py-1.5 border border-slate-300 rounded text-sm font-mono"
              />
              <button
                type="button"
                onClick={handleFreezeBucket}
                className="px-3 py-1.5 rounded bg-amber-700 hover:bg-amber-800 text-white text-xs font-medium"
              >
                Bekukan Bucket
              </button>
            </div>
          </div>
          {overview && (
            <p className="text-xs text-slate-500">
              Status Klaster: <span className="font-mono text-slate-800">{overview.cluster_health.status}</span> ·
              Tenant: {overview.tenants_total} · Bucket: {overview.buckets_total} · Terpakai:{" "}
              {formatBytes(overview.total_used_bytes)}
            </p>
          )}
        </section>
      </div>

      {overview && (
        <section className="bg-white border border-slate-200 rounded-lg overflow-x-auto">
          <div className="px-4 py-3 border-b border-slate-200 font-semibold text-sm text-slate-900">
            Matriks Komitmen SLA (Tabel 4.7)
          </div>
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th className="px-4 py-2">Parameter</th>
                <th className="px-4 py-2">Skala Lab SKJ</th>
                <th className="px-4 py-2">Skala Produksi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {overview.sla_matrix.map((row) => (
                <tr key={row.parameter}>
                  <td className="px-4 py-2 font-medium">{row.parameter}</td>
                  <td className="px-4 py-2 text-slate-700">{row.lab_skj}</td>
                  <td className="px-4 py-2 text-slate-700">{row.production}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section className="bg-white border border-slate-200 rounded-lg overflow-x-auto">
        <div className="px-4 py-3 border-b border-slate-200 font-semibold text-sm text-slate-900 flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-amber-600" />
          Immutable Audit Trail (UU PDP & Loki)
        </div>
        <table className="w-full text-xs text-left">
          <thead className="bg-slate-50 uppercase text-slate-500 border-b border-slate-200">
            <tr>
              <th className="px-4 py-2">Waktu</th>
              <th className="px-4 py-2">Aktor</th>
              <th className="px-4 py-2">Aksi</th>
              <th className="px-4 py-2">Target</th>
              <th className="px-4 py-2">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {logs.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-5 text-center text-slate-500">
                  Belum ada catatan audit (login terlebih dahulu).
                </td>
              </tr>
            ) : (
              logs.map((entry) => (
                <tr key={entry.id}>
                  <td className="px-4 py-2 font-mono">{new Date(entry.created_at).toLocaleString("id-ID")}</td>
                  <td className="px-4 py-2">{entry.actor_email}</td>
                  <td className="px-4 py-2 font-mono">{entry.action}</td>
                  <td className="px-4 py-2 font-mono">{entry.resource_id}</td>
                  <td className="px-4 py-2">{entry.status}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>
    </div>
  );
}
