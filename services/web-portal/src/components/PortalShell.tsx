"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  CreditCard,
  Database,
  HardDrive,
  KeyRound,
  LogIn,
  LogOut,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useState } from "react";

import { clearAuthSession, UserProfile } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: HardDrive },
  { href: "/buckets", label: "Buckets & WORM", icon: Database },
  { href: "/keys", label: "S3 Access Keys", icon: KeyRound },
  { href: "/backup", label: "Restic Backup", icon: ShieldCheck },
  { href: "/billing", label: "Paket & TCO", icon: CreditCard },
  { href: "/ops", label: "Lab SKJ Ops", icon: Activity },
];

export function PortalShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);

  useEffect(() => {
    const raw = window.localStorage.getItem("monggo_user");
    if (raw) {
      try {
        setUser(JSON.parse(raw) as UserProfile);
      } catch {
        setUser(null);
      }
    }
  }, [pathname]);

  function handleLogout() {
    clearAuthSession();
    setUser(null);
    router.push("/login");
  }

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-slate-50 text-slate-900">
      <aside className="w-full md:w-64 bg-slate-900 text-slate-100 flex flex-col justify-between shrink-0">
        <div>
          <div className="px-5 py-5 border-b border-slate-800">
            <div className="flex items-center gap-2.5">
              <div className="h-8 w-8 rounded bg-teal-600 flex items-center justify-center font-bold text-sm text-white">
                MS
              </div>
              <div>
                <p className="font-semibold text-sm tracking-tight">Monggo Simpan</p>
                <p className="text-[11px] text-slate-400">Lab SKJ UGM · S3 EC:4</p>
              </div>
            </div>
          </div>

          <nav className="p-3 space-y-1">
            {NAV_ITEMS.map((item) => {
              const active = pathname === item.href;
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors ${
                    active
                      ? "bg-teal-700 text-white font-medium"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="p-4 border-t border-slate-800 text-xs">
          {user ? (
            <div className="space-y-2">
              <div className="truncate font-medium text-slate-200">{user.full_name}</div>
              <div className="truncate text-slate-400">{user.email}</div>
              <div className="flex items-center gap-1.5">
                <span className="px-1.5 py-0.5 rounded bg-slate-800 text-teal-300 uppercase text-[10px] font-mono">
                  {user.role}
                </span>
                {user.is_student_verified && (
                  <span className="px-1.5 py-0.5 rounded bg-emerald-900/60 text-emerald-300 text-[10px]">
                    .ac.id
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={handleLogout}
                className="w-full mt-2 flex items-center justify-center gap-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 transition-colors"
              >
                <LogOut className="h-3.5 w-3.5" />
                Keluar
              </button>
            </div>
          ) : (
            <Link
              href="/login"
              className="flex items-center justify-center gap-1.5 px-3 py-2 rounded bg-teal-600 hover:bg-teal-500 text-white font-medium transition-colors"
            >
              <LogIn className="h-3.5 w-3.5" />
              Masuk / Daftar
            </Link>
          )}
        </div>
      </aside>

      <main className="flex-1 min-w-0 p-6 md:p-8 max-w-6xl">{children}</main>
    </div>
  );
}
