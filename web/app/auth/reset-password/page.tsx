"use client";

import { useState, useSyncExternalStore, type FormEvent } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, KeyRound, Loader2 } from "lucide-react";
import { ThemeToggle } from "@/components/theme-toggle";
import { confirmPasswordReset, getAccountAccessCapabilities } from "@/lib/p7-api";
import { buildPasswordResetConfirm, describeP7Error, isCapabilityAvailable, PASSWORD_MIN, passwordResetErrors, readInvitationToken } from "@/lib/p7-model";
import { resetSessionState } from "@/lib/session-reset";
import { toast } from "@/lib/toast";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}
const readHash = () => window.location.hash;
const serverHash = () => "";

export default function ResetPasswordPage() {
  const queryClient = useQueryClient();
  const token = readInvitationToken(useSyncExternalStore(subscribe, readHash, serverHash));
  const capabilities = useQuery({
    queryKey: ["account-access-capabilities"],
    queryFn: getAccountAccessCapabilities,
    retry: false,
  });

  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  const available = isCapabilityAvailable(capabilities.data, "password_recovery");
  const fieldErrors = passwordResetErrors(next, confirm);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    setError("");
    if (!token || Object.keys(fieldErrors).length > 0) return;
    setBusy(true);
    try {
      await confirmPasswordReset(buildPasswordResetConfirm(token, next));
      window.history.replaceState(null, "", window.location.pathname);
      resetSessionState(queryClient);
      setDone(true);
      toast.success("Password updated. Sign in with your new password.");
    } catch (err) {
      const msg = describeP7Error(err).message;
      setError(msg);
      toast.error(msg);
    } finally {
      setNext("");
      setConfirm("");
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen min-h-[100dvh] bg-[#F7F6F5] dark:bg-[#1E2021] text-[#1A1A1A] dark:text-[#F3F4F6] flex flex-col justify-between font-sans w-full max-w-full overflow-x-hidden">
      <header className="w-full max-w-[1560px] mx-auto px-4 sm:px-6 py-4 sm:py-6 flex items-center justify-between">
        <Link href="/" className="font-display text-2xl font-bold tracking-tight text-[#1E2021] dark:text-white">
          OrderFit
        </Link>
        <div className="flex items-center gap-4 sm:gap-6 text-sm text-[#737373] dark:text-neutral-400 font-medium">
          <ThemeToggle variant="pill" />
          <Link href="/auth/signin" className="hover:text-[#1E2021] dark:hover:text-white transition-colors">
            Log In
          </Link>
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 py-6 sm:py-10 w-full max-w-full">
        <div className="w-full max-w-[440px] bg-white dark:bg-[#181A1B] border border-[#E8E6E1] dark:border-[#2A2C2D] rounded-2xl p-5 sm:p-8 md:p-10 shadow-xs dark:shadow-none">
          <div className="mx-auto w-12 h-12 rounded-2xl bg-[#FAF9F7] dark:bg-[#222425] border border-[#E8E6E1] dark:border-[#2A2C2D] flex items-center justify-center mb-5">
            {done ? <CheckCircle2 className="size-5 text-[#004D3B] dark:text-[#B5F2C6]" /> : <KeyRound className="size-5 text-[#004D3B] dark:text-[#B5F2C6]" />}
          </div>

          {capabilities.isPending ? (
            <div className="flex items-center justify-center gap-2 py-4 text-sm text-[#737373] dark:text-neutral-400" role="status">
              <Loader2 className="size-4 animate-spin" />
              <span>Checking password recovery availability…</span>
            </div>
          ) : !available ? (
            <>
              <h1 className="text-xl sm:text-2xl font-bold text-center text-[#1E2021] dark:text-white mb-2 font-display tracking-tight">
                Password recovery isn&apos;t available yet
              </h1>
              <p className="text-center text-xs sm:text-sm text-[#737373] dark:text-neutral-400 leading-relaxed mb-6">
                Email-based password reset is not enabled in this environment.
              </p>
            </>
          ) : done ? (
            <>
              <h1 className="text-xl sm:text-2xl font-bold text-center text-[#1E2021] dark:text-white mb-2 font-display tracking-tight">
                Password updated
              </h1>
              <p className="text-center text-xs sm:text-sm text-[#737373] dark:text-neutral-400 leading-relaxed mb-6" role="status">
                Your password has been reset and existing sessions were signed out. Sign in with your new password.
              </p>
              <Link
                href="/auth/signin?reason=password-changed"
                className="w-full py-2.5 px-4 mb-2 rounded-xl bg-[#004D3B] hover:bg-[#003B2D] text-white text-sm font-semibold flex items-center justify-center transition-colors"
              >
                Continue to Log In
              </Link>
            </>
          ) : !token ? (
            <>
              <h1 className="text-xl sm:text-2xl font-bold text-center text-[#1E2021] dark:text-white mb-2 font-display tracking-tight">
                Reset link required
              </h1>
              <p role="alert" className="rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/40 p-3 text-xs sm:text-sm text-red-700 dark:text-red-400 mb-6">
                This page needs the full password reset link from your email, including the part after the # sign.
              </p>
              <Link
                href="/auth/forgot-password"
                className="w-full py-2.5 px-4 mb-2 rounded-xl bg-[#004D3B] hover:bg-[#003B2D] text-white text-sm font-semibold flex items-center justify-center transition-colors"
              >
                Request a new reset link
              </Link>
            </>
          ) : (
            <>
              <h1 className="text-xl sm:text-2xl font-bold text-center text-[#1E2021] dark:text-white mb-2 font-display tracking-tight">
                Choose a new password
              </h1>
              <p className="text-center text-xs sm:text-sm text-[#737373] dark:text-neutral-400 leading-relaxed mb-6">
                Use at least {PASSWORD_MIN} characters. Completing this reset signs out any existing sessions.
              </p>
              <form onSubmit={handleSubmit} className="space-y-4 mb-4" noValidate>
                <div>
                  <label htmlFor="new-password" className="block text-xs font-medium text-[#525252] dark:text-neutral-300 mb-1.5">
                    New password
                  </label>
                  <input
                    id="new-password"
                    type="password"
                    autoComplete="new-password"
                    value={next}
                    onChange={e => setNext(e.target.value)}
                    className="w-full rounded-xl border border-[#E8E6E1] dark:border-[#2A2C2D] bg-[#FAF9F7] dark:bg-[#222425] px-3.5 py-2.5 text-sm text-[#1E2021] dark:text-white outline-none focus:border-[#004D3B] dark:focus:border-[#B5F2C6]"
                  />
                  {touched && fieldErrors.next && <span role="alert" className="block mt-1 text-xs text-red-700 dark:text-red-400">{fieldErrors.next}</span>}
                </div>
                <div>
                  <label htmlFor="confirm-password" className="block text-xs font-medium text-[#525252] dark:text-neutral-300 mb-1.5">
                    Repeat new password
                  </label>
                  <input
                    id="confirm-password"
                    type="password"
                    autoComplete="new-password"
                    value={confirm}
                    onChange={e => setConfirm(e.target.value)}
                    className="w-full rounded-xl border border-[#E8E6E1] dark:border-[#2A2C2D] bg-[#FAF9F7] dark:bg-[#222425] px-3.5 py-2.5 text-sm text-[#1E2021] dark:text-white outline-none focus:border-[#004D3B] dark:focus:border-[#B5F2C6]"
                  />
                  {touched && fieldErrors.confirm && <span role="alert" className="block mt-1 text-xs text-red-700 dark:text-red-400">{fieldErrors.confirm}</span>}
                </div>
                {error && (
                  <p role="alert" className="rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/40 p-3 text-xs text-red-700 dark:text-red-400">
                    {error}
                  </p>
                )}
                <button
                  type="submit"
                  disabled={busy}
                  className="w-full py-2.5 px-4 rounded-xl bg-[#004D3B] hover:bg-[#003B2D] text-white text-sm font-semibold transition-colors disabled:opacity-50"
                >
                  {busy ? "Resetting…" : "Reset password"}
                </button>
              </form>
            </>
          )}

          <Link
            href="/auth/signin"
            className="w-full py-2.5 px-4 rounded-xl bg-transparent hover:bg-[#FAF9F7] dark:hover:bg-[#222425] text-xs sm:text-sm font-medium text-[#737373] dark:text-neutral-400 hover:text-[#1E2021] dark:hover:text-white transition-colors flex items-center justify-center gap-2"
          >
            <ArrowLeft className="size-3.5" />
            <span>Back to Log In</span>
          </Link>
        </div>
      </main>

      <footer className="w-full max-w-[1560px] mx-auto px-4 sm:px-6 py-4 text-center text-xs text-[#737373] dark:text-neutral-400">
        &copy; {new Date().getFullYear()} OrderFit Inc. All rights reserved.
      </footer>
    </div>
  );
}
