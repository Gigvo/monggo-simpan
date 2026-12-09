"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

import { apiRequest, saveAuthSession, UserProfile } from "@/lib/api";

interface AuthResponse {
  access_token: string;
  user: UserProfile;
}

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isAcademic = email.trim().toLowerCase().endsWith(".ac.id");

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const endpoint = mode === "login" ? "/api/v1/auth/login" : "/api/v1/auth/register";
      const body =
        mode === "login" ? { email, password } : { email, full_name: fullName, password };
      const res = await apiRequest<AuthResponse>(endpoint, {
        method: "POST",
        body: JSON.stringify(body),
      });
      saveAuthSession(res.access_token, res.user);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal melakukan autentikasi.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="max-w-md mx-auto mt-8 bg-white border border-slate-200 rounded-lg p-6 space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">
          {mode === "login" ? "Masuk ke Monggo Simpan" : "Daftar Akun Tenant"}
        </h1>
        <p className="text-sm text-slate-600 mt-1">
          Akses portal manajemen bucket S3, kuota, access key, dan Restic backup.
        </p>
      </div>

      <div className="grid grid-cols-2 bg-slate-100 p-1 rounded-md text-sm">
        <button
          type="button"
          onClick={() => setMode("login")}
          className={`py-1.5 rounded font-medium ${mode === "login" ? "bg-white shadow-sm text-slate-900" : "text-slate-600"}`}
        >
          Masuk
        </button>
        <button
          type="button"
          onClick={() => setMode("register")}
          className={`py-1.5 rounded font-medium ${mode === "register" ? "bg-white shadow-sm text-slate-900" : "text-slate-600"}`}
        >
          Daftar Baru
        </button>
      </div>

      {error && (
        <div className="p-3 rounded bg-rose-50 border border-rose-200 text-rose-800 text-sm">{error}</div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        {mode === "register" && (
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Nama Lengkap</label>
            <input
              type="text"
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Contoh: Dika Lab SKJ"
              className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
            />
          </div>
        )}

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">Email</label>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="nama@mail.ugm.ac.id"
            className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
          />
          {mode === "register" && isAcademic && (
            <p className="text-xs text-emerald-700 mt-1 font-medium">
              Domain .ac.id terdeteksi — otomatis mengaktifkan Paket Mahasiswa / Starter 15 GB gratis.
            </p>
          )}
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">Password</label>
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Minimal 8 karakter"
            className="w-full px-3 py-2 border border-slate-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
          />
        </div>

        <button
          type="submit"
          disabled={loading}
          className="w-full py-2 px-4 rounded-md bg-teal-700 hover:bg-teal-800 disabled:opacity-50 text-white text-sm font-medium transition-colors"
        >
          {loading ? "Memproses..." : mode === "login" ? "Masuk" : "Buat Akun"}
        </button>
      </form>
    </div>
  );
}
