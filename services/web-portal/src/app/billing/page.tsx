"use client";

import { useEffect, useState } from "react";
import { CheckCircle2 } from "lucide-react";

import { apiRequest, getStoredToken, PlanSpec } from "@/lib/api";
import { estimateAwsSavings, formatIdr } from "@/lib/format";

export default function BillingPage() {
  const [plans, setPlans] = useState<PlanSpec[]>([]);
  const [storageTb, setStorageTb] = useState(1);
  const [egressMultiplier, setEgressMultiplier] = useState(1);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<PlanSpec[]>("/api/v1/billing/plans")
      .then(setPlans)
      .catch((err: Error) => setError(err.message));
  }, []);

  async function handleSubscribe(planCode: string) {
    setError(null);
    setMessage(null);
    if (!getStoredToken()) {
      setError("Silakan login terlebih dahulu untuk memilih paket.");
      return;
    }
    try {
      const inv = await apiRequest<{ id: number; amount_idr: number; plan_code: string }>("/api/v1/billing/subscribe", {
        method: "POST",
        body: JSON.stringify({ plan_code: planCode, tb_quantity: 10 }),
      });
      setMessage(`Paket ${inv.plan_code} aktif (Invoice #${inv.id}: ${formatIdr(inv.amount_idr)}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mengaktifkan paket.");
    }
  }

  const cmp = estimateAwsSavings(storageTb, egressMultiplier);

  return (
    <div className="space-y-6">
      <header className="border-b border-slate-200 pb-4">
        <h1 className="text-2xl font-semibold text-slate-900">Paket Flat-Rate Rupiah & Simulasi TCO vs AWS S3</h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Tanpa biaya egress, tanpa kartu kredit USD, dan kepastian biaya bulanan (Tabel 4.5 & Tabel 4.6).
        </p>
      </header>

      {error && <div className="p-3 rounded bg-rose-50 border border-rose-200 text-rose-800 text-sm">{error}</div>}
      {message && <div className="p-3 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm">{message}</div>}

      <section className="p-5 rounded-lg bg-white border border-slate-200 space-y-4">
        <h2 className="font-semibold text-slate-900">Kalkulator Penghematan vs AWS S3 Singapore (ap-southeast-1)</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="space-y-4">
            <div>
              <div className="flex justify-between text-sm mb-1">
                <span>Kapasitas Penyimpanan</span>
                <span className="font-mono font-semibold">{storageTb} TB</span>
              </div>
              <input
                type="range"
                min={1}
                max={50}
                step={1}
                value={storageTb}
                onChange={(e) => setStorageTb(Number(e.target.value))}
                className="w-full accent-teal-700"
              />
            </div>
            <div>
              <div className="flex justify-between text-sm mb-1">
                <span>Unduhan Data / Egress per Bulan</span>
                <span className="font-mono font-semibold">{egressMultiplier}× kapasitas</span>
              </div>
              <input
                type="range"
                min={0}
                max={3}
                step={0.5}
                value={egressMultiplier}
                onChange={(e) => setEgressMultiplier(Number(e.target.value))}
                className="w-full accent-teal-700"
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3 text-center">
            <div className="p-3 rounded bg-teal-50 border border-teal-200">
              <p className="text-xs text-teal-800">Monggo Simpan</p>
              <p className="text-lg font-semibold text-teal-950 mt-1 tabular-nums">{formatIdr(cmp.monggoIdr)}</p>
              <p className="text-[11px] text-teal-700">Flat / bulan</p>
            </div>
            <div className="p-3 rounded bg-slate-100 border border-slate-200">
              <p className="text-xs text-slate-600">AWS S3 + Egress</p>
              <p className="text-lg font-semibold text-slate-900 mt-1 tabular-nums">{formatIdr(cmp.awsTotalIdr)}</p>
              <p className="text-[11px] text-slate-500">Kurs Rp16.000/USD</p>
            </div>
            <div className="p-3 rounded bg-emerald-50 border border-emerald-200">
              <p className="text-xs text-emerald-800">Penghematan</p>
              <p className="text-lg font-semibold text-emerald-800 mt-1 tabular-nums">{cmp.savingsPercent}%</p>
              <p className="text-[11px] text-emerald-700">Hemat biaya egress</p>
            </div>
          </div>
        </div>
      </section>

      <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {plans.map((plan) => (
          <div key={plan.code} className="p-5 rounded-lg bg-white border border-slate-200 flex flex-col justify-between space-y-4">
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold text-slate-900">{plan.name}</h3>
                <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-mono">
                  {plan.quota_gb >= 1024 ? `${plan.quota_gb / 1024} TB` : `${plan.quota_gb} GB`}
                </span>
              </div>
              <p className="text-2xl font-bold text-slate-900 tabular-nums">
                {plan.monthly_price_idr === 0 ? "Gratis" : formatIdr(plan.monthly_price_idr)}
                {plan.monthly_price_idr > 0 && <span className="text-xs font-normal text-slate-500"> / bln</span>}
              </p>
              <p className="text-xs text-slate-500">Egress: {plan.egress_policy} · {plan.target_segment}</p>
              <ul className="space-y-1 pt-2 text-sm text-slate-700">
                {plan.features.map((feat) => (
                  <li key={feat} className="flex items-center gap-1.5">
                    <CheckCircle2 className="h-3.5 w-3.5 text-teal-700 shrink-0" />
                    <span>{feat}</span>
                  </li>
                ))}
              </ul>
            </div>

            <button
              type="button"
              onClick={() => handleSubscribe(plan.code)}
              className="w-full py-2 px-3 rounded-md bg-slate-900 hover:bg-slate-800 text-white text-sm font-medium transition-colors"
            >
              Aktifkan Paket
            </button>
          </div>
        ))}
      </section>
    </div>
  );
}
