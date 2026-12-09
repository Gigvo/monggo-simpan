"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, Database, Lock, Server, ShieldAlert } from "lucide-react";

import { apiRequest, BucketItem, getStoredToken, S3_PUBLIC_ENDPOINT, UserProfile } from "@/lib/api";
import { estimateAwsSavings, formatBytes, formatIdr } from "@/lib/format";

export default function DashboardPage() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [buckets, setBuckets] = useState<BucketItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!getStoredToken()) return;
    Promise.all([
      apiRequest<UserProfile>("/api/v1/auth/me"),
      apiRequest<BucketItem[]>("/api/v1/buckets"),
    ])
      .then(([u, b]) => {
        setUser(u);
        setBuckets(b);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  const totalUsed = buckets.reduce((acc, b) => acc + b.used_bytes, 0);
  const wormCount = buckets.filter((b) => b.object_lock_enabled).length;
  const sampleSavings = estimateAwsSavings(1, 1);

  return (
    <div className="space-y-6">
      <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Console Layanan S3 & Automated Backup
          </h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Endpoint S3 TLS 1.3: <code className="text-teal-700 font-medium">{S3_PUBLIC_ENDPOINT}</code> ·
            Erasure Coding EC:4 (4 Node × 4 Drive)
          </p>
        </div>
        <Link
          href="/buckets"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-teal-700 hover:bg-teal-800 text-white text-sm font-medium transition-colors"
        >
          Kelola Bucket <ArrowRight className="h-4 w-4" />
        </Link>
      </header>

      {error && (
        <div className="p-3 rounded-md bg-rose-50 border border-rose-200 text-rose-800 text-sm">{error}</div>
      )}

      {!user && (
        <div className="p-4 rounded-lg bg-white border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <p className="font-medium text-slate-900">Belum masuk ke akun tenant Lab SKJ</p>
            <p className="text-sm text-slate-600">
              Gunakan email <code className="font-mono">.ac.id</code> untuk otomatis mengaktifkan paket
              Mahasiswa / Starter 15 GB gratis tanpa biaya egress.
            </p>
          </div>
          <Link
            href="/login"
            className="px-4 py-2 rounded-md bg-slate-900 hover:bg-slate-800 text-white text-sm font-medium shrink-0 text-center"
          >
            Masuk / Daftar Sekarang
          </Link>
        </div>
      )}

      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-4 rounded-lg bg-white border border-slate-200">
          <div className="flex items-center justify-between text-slate-500 text-xs uppercase tracking-wider">
            <span>Kuota Paket</span>
            <Server className="h-4 w-4 text-teal-700" />
          </div>
          <p className="text-2xl font-semibold mt-2 tabular-nums">
            {user ? formatBytes(user.quota_bytes) : "15 GB – 324 TB"}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            {user ? `Paket: ${user.plan_code} · Terpakai ${formatBytes(totalUsed)}` : "Flat-rate Rupiah, 0 egress fee"}
          </p>
        </div>

        <div className="p-4 rounded-lg bg-white border border-slate-200">
          <div className="flex items-center justify-between text-slate-500 text-xs uppercase tracking-wider">
            <span>Bucket Aktif</span>
            <Database className="h-4 w-4 text-teal-700" />
          </div>
          <p className="text-2xl font-semibold mt-2 tabular-nums">{buckets.length}</p>
          <p className="text-xs text-slate-500 mt-1">{wormCount} bucket dilindungi WORM Object Lock</p>
        </div>

        <div className="p-4 rounded-lg bg-white border border-slate-200">
          <div className="flex items-center justify-between text-slate-500 text-xs uppercase tracking-wider">
            <span>Keamanan & UU PDP</span>
            <Lock className="h-4 w-4 text-teal-700" />
          </div>
          <p className="text-2xl font-semibold mt-2">TLS 1.3 + SSE-S3</p>
          <p className="text-xs text-slate-500 mt-1">Kunci Vault KMS · Residensi data Indonesia</p>
        </div>

        <div className="p-4 rounded-lg bg-white border border-slate-200">
          <div className="flex items-center justify-between text-slate-500 text-xs uppercase tracking-wider">
            <span>Hemat vs AWS S3</span>
            <ShieldAlert className="h-4 w-4 text-emerald-700" />
          </div>
          <p className="text-2xl font-semibold mt-2 text-emerald-700 tabular-nums">
            {sampleSavings.savingsPercent}%
          </p>
          <p className="text-xs text-slate-500 mt-1">
            1 TB + 1× egress: {formatIdr(sampleSavings.monggoIdr)} vs {formatIdr(sampleSavings.awsTotalIdr)}
          </p>
        </div>
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="p-5 rounded-lg bg-white border border-slate-200 space-y-3">
          <h2 className="font-semibold text-slate-900">Arsitektur Klaster Lab SKJ (EC:4)</h2>
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-slate-500">Topologi Storage</dt>
            <dd className="font-mono text-slate-800">4 Node × 4 Disk × 250 GB</dd>
            <dt className="text-slate-500">Kapasitas Mentah / Efektif</dt>
            <dd className="font-mono text-slate-800">4,00 TB / 2,70 TB</dd>
            <dt className="text-slate-500">Toleransi Kegagalan</dt>
            <dd className="text-slate-800">Hingga 4 drive atau 1 node penuh</dd>
            <dt className="text-slate-500">Isolasi VLAN</dt>
            <dd className="font-mono text-slate-800">VLAN 10 / 20 / 30</dd>
          </dl>
        </div>

        <div className="p-5 rounded-lg bg-white border border-slate-200 space-y-3">
          <h2 className="font-semibold text-slate-900">Aksi Cepat Operator & Tenant</h2>
          <div className="grid grid-cols-2 gap-2.5 text-sm">
            <Link href="/buckets" className="p-3 rounded border border-slate-200 hover:border-teal-600 transition-colors">
              <p className="font-medium">Buat Bucket WORM</p>
              <p className="text-xs text-slate-500 mt-0.5">Retensi anti-ransomware 30 hari</p>
            </Link>
            <Link href="/keys" className="p-3 rounded border border-slate-200 hover:border-teal-600 transition-colors">
              <p className="font-medium">Terbitkan S3 Key</p>
              <p className="text-xs text-slate-500 mt-0.5">Least-privilege AWSv4 key</p>
            </Link>
            <Link href="/backup" className="p-3 rounded border border-slate-200 hover:border-teal-600 transition-colors">
              <p className="font-medium">Setup Backup Restic</p>
              <p className="text-xs text-slate-500 mt-0.5">Zero-knowledge AES-256 + systemd</p>
            </Link>
            <Link href="/ops" className="p-3 rounded border border-slate-200 hover:border-teal-600 transition-colors">
              <p className="font-medium">Simulasi PUE & NIST</p>
              <p className="text-xs text-slate-500 mt-0.5">Audit log, PUE, dan isolasi insiden</p>
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
