"use client";

import { useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, Loader2, MailCheck } from "lucide-react";
import { ThemeToggle } from "@/components/theme-toggle";
import { ApiError } from "@/lib/orderfit-api";
import { confirmEmailVerification, getAccountAccessCapabilities, getSession } from "@/lib/p7-api";
import { buildTokenConfirm, describeP7Error, isCapabilityAvailable, readInvitationToken } from "@/lib/p7-model";
import { toast } from "@/lib/toast";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}
const readHash = () => window.location.hash;
const serverHash = () => "";

export default function VerifyEmailPage() {
  const queryClient = useQueryClient();
  const token = readInvitationToken(useSyncExternalStore(subscribe, readHash, serverHash));
  const capabilities = useQuery({
    queryKey: ["account-access-capabilities"],
    queryFn: getAccountAccessCapabilities,
    retry: false,
  });
  const session = useQuery({
    queryKey: ["verify-email-session"],
    queryFn: getSession,
    retry: false,
    staleTime: 0,
  });

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  const available = isCapabilityAvailable(capabilities.data, "email_verification");
  const signedOut = session.error instanceof ApiError && session.error.status === 401;

  async function confirm() {
    if (!token) return;
    setBusy(true);
    setError("");
    try {
      await confirmEmailVerification(buildTokenConfirm(token));
      window.history.replaceState(null, "", window.location.pathname);
      void queryClient.invalidateQueries();
      setDone(true);
      toast.success("Email verified.");
    } catch (err) {
      const msg = describeP7Error(err).message;
      setError(msg);
      toast.error(msg);
    } finally {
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
          <Link href="/settings" className="hover:text-[#1E2021] dark:hover:text-white transition-colors">
            Settings
          </Link>
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 py-6 sm:py-10 w-full max-w-full">
        <div className="w-full max-w-[440px] bg-white dark:bg-[#181A1B] border border-[#E8E6E1] dark:border-[#2A2C2D] rounded-2xl p-5 sm:p-8 md:p-10 shadow-xs dark:shadow-none">
          <div className="mx-auto w-12 h-12 rounded-2xl bg-[#FAF9F7] dark:bg-[#222425] border border-[#E8E6E1] dark:border-[#2A2C2D] flex items-center justify-center mb-5">
            {done ? <CheckCircle2 className="size-5 text-[#004D3B] dark:text-[#B5F2C6]" /> : <MailCheck className="size-5 text-[#004D3B] dark:text-[#B5F2C6]" />}
          </div>

          {capabilities.isPending || session.isPending ? (
            <div className="flex items-center justify-center gap-2 py-4 text-sm text-[#737373] dark:text-neutral-400" role="status">
              <Loader2 className="size-4 animate-spin" />
              <span>Checking verification status…</span>
            </div>
          ) : !available ? (
            <>
              <h1 className="text-xl sm:text-2xl font-bold text-center text-[#1E2021] dark:text-white mb-2 font-display tracking-tight">
                Email verification isn&apos;t available yet
              </h1>
              <p className="text-center text-xs sm:text-sm text-[#737373] dark:text-neutral-400 leading-relaxed mb-6">
                Email verification is not enabled in this environment.
              </p>
            </>
          ) : done ? (
            <>
              <h1 className="text-xl sm:text-2xl font-bold text-center text-[#1E2021] dark:text-white mb-2 font-display tracking-tight">
                Email verified
              </h1>
              <p className="text-center text-xs sm:text-sm text-[#737373] dark:text-neutral-400 leading-relaxed mb-6" role="status">
                Your account email address is now verified.
              </p>
              <Link
                href="/settings"
                className="w-full py-2.5 px-4 mb-2 rounded-xl bg-[#004D3B] hover:bg-[#003B2D] text-white text-sm font-semibold flex items-center justify-center transition-colors"
              >
                Return to Settings
              </Link>
            </>
          ) : !token ? (
            <>
              <h1 className="text-xl sm:text-2xl font-bold text-center text-[#1E2021] dark:text-white mb-2 font-display tracking-tight">
                Verification link required
              </h1>
              <p role="alert" className="rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/40 p-3 text-xs sm:text-sm text-red-700 dark:text-red-400 mb-6">
                This page needs the full verification link from your email, including the part after the # sign.
              </p>
            </>
          ) : signedOut ? (
            <>
              <h1 className="text-xl sm:text-2xl font-bold text-center text-[#1E2021] dark:text-white mb-2 font-display tracking-tight">
                Sign in to verify your email
              </h1>
              <p className="text-center text-xs sm:text-sm text-[#737373] dark:text-neutral-400 leading-relaxed mb-6">
                Sign in to your OrderFit account first, then open the verification link from your email again to confirm.
              </p>
              <Link
                href="/auth/signin?next=/settings"
                className="w-full py-2.5 px-4 mb-2 rounded-xl bg-[#004D3B] hover:bg-[#003B2D] text-white text-sm font-semibold flex items-center justify-center transition-colors"
              >
                Sign in
              </Link>
            </>
          ) : session.isError ? (
            <div role="alert" className="space-y-3 rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/40 p-3 text-xs sm:text-sm text-red-700 dark:text-red-400 mb-6">
              <p>{describeP7Error(session.error).message}</p>
              <button type="button" className="underline font-medium" onClick={() => void session.refetch()}>
                Retry
              </button>
            </div>
          ) : (
            <>
              <h1 className="text-xl sm:text-2xl font-bold text-center text-[#1E2021] dark:text-white mb-2 font-display tracking-tight">
                Confirm email verification
              </h1>
              <p className="text-center text-xs sm:text-sm text-[#737373] dark:text-neutral-400 leading-relaxed mb-6">
                Signed in as <strong className="text-[#1E2021] dark:text-white">{session.data.email}</strong>. Click below to verify this email address.
              </p>
              {error && (
                <p role="alert" className="rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/40 p-3 text-xs text-red-700 dark:text-red-400 mb-4">
                  {error}
                </p>
              )}
              <button
                type="button"
                disabled={busy}
                onClick={() => void confirm()}
                className="w-full py-2.5 px-4 mb-4 rounded-xl bg-[#004D3B] hover:bg-[#003B2D] text-white text-sm font-semibold transition-colors disabled:opacity-50"
              >
                {busy ? "Verifying…" : "Verify email"}
              </button>
            </>
          )}

          <Link
            href="/settings"
            className="w-full py-2.5 px-4 rounded-xl bg-transparent hover:bg-[#FAF9F7] dark:hover:bg-[#222425] text-xs sm:text-sm font-medium text-[#737373] dark:text-neutral-400 hover:text-[#1E2021] dark:hover:text-white transition-colors flex items-center justify-center gap-2"
          >
            <ArrowLeft className="size-3.5" />
            <span>Back to Settings</span>
          </Link>
        </div>
      </main>

      <footer className="w-full max-w-[1560px] mx-auto px-4 sm:px-6 py-4 text-center text-xs text-[#737373] dark:text-neutral-400">
        &copy; {new Date().getFullYear()} OrderFit Inc. All rights reserved.
      </footer>
    </div>
  );
}
