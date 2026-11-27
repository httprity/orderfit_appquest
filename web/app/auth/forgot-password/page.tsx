"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, Loader2, Mail } from "lucide-react";
import { ThemeToggle } from "@/components/theme-toggle";
import { getAccountAccessCapabilities, requestPasswordReset } from "@/lib/p7-api";
import { buildPasswordResetRequest, describeP7Error, emailValid, isCapabilityAvailable } from "@/lib/p7-model";
import { toast } from "@/lib/toast";

export default function ForgotPasswordPage() {
  const capabilities = useQuery({
    queryKey: ["account-access-capabilities"],
    queryFn: getAccountAccessCapabilities,
    retry: false,
  });
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);

  const available = isCapabilityAvailable(capabilities.data, "password_recovery");

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    if (!emailValid(email)) {
      setError("Enter a valid email address.");
      return;
    }
    setBusy(true);
    try {
      await requestPasswordReset(buildPasswordResetRequest(email));
      setSent(true);
      toast.success("If an account exists for that email, a reset link has been sent.");
    } catch (err) {
      const msg = describeP7Error(err).message;
      setError(msg);
      toast.error(msg);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen min-h-[100dvh] bg-[#F7F6F5] dark:bg-[#1E2021] text-[#1A1A1A] dark:text-[#F3F4F6] flex flex-col justify-between selection:bg-neutral-300 dark:selection:bg-neutral-700 selection:text-neutral-900 dark:selection:text-white font-sans w-full max-w-full overflow-x-hidden">
      {/* Top Navigation Bar */}
      <header className="w-full max-w-[1560px] mx-auto px-4 sm:px-6 py-4 sm:py-6 flex items-center justify-between">
        <Link href="/" className="flex items-center gap-2 group outline-none">
          <span className="font-display text-2xl font-bold tracking-tight text-[#1E2021] dark:text-white group-hover:text-neutral-600 dark:group-hover:text-neutral-300 transition-colors">
            OrderFit
          </span>
        </Link>

        <div className="flex items-center gap-4 sm:gap-6 text-sm text-[#737373] dark:text-neutral-400 font-medium">
          <ThemeToggle variant="pill" />
          <Link href="/auth/signin" className="hover:text-[#1E2021] dark:hover:text-white transition-colors outline-none">
            Log In
          </Link>
          <Link href="/auth/signup" className="hover:text-[#1E2021] dark:hover:text-white transition-colors outline-none">
            Sign Up
          </Link>
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 py-6 sm:py-10 w-full max-w-full">
        <div className="w-full max-w-[440px] bg-white dark:bg-[#181A1B] border border-[#E8E6E1] dark:border-[#2A2C2D] rounded-2xl p-5 sm:p-8 md:p-10 shadow-xs dark:shadow-none">
          <div className="mx-auto w-12 h-12 rounded-2xl bg-[#FAF9F7] dark:bg-[#222425] border border-[#E8E6E1] dark:border-[#2A2C2D] flex items-center justify-center text-[#1E2021] dark:text-white mb-5 shadow-xs">
            {sent ? <CheckCircle2 className="size-5 text-[#004D3B] dark:text-[#B5F2C6]" /> : <Mail className="size-5 text-[#004D3B] dark:text-[#B5F2C6]" />}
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
                Email-based password reset is not enabled in this environment. If you are signed in on another device, change your
                password in Settings. Otherwise ask a business owner or administrator for help with your account.
              </p>
            </>
          ) : sent ? (
            <>
              <h1 className="text-xl sm:text-2xl font-bold text-center text-[#1E2021] dark:text-white mb-2 font-display tracking-tight">
                Check your email
              </h1>
              <p className="text-center text-xs sm:text-sm text-[#737373] dark:text-neutral-400 leading-relaxed mb-6" role="status">
                If an account exists for that email address, we sent a password reset link. Open the link in your email to set a new password.
              </p>
              <button
                type="button"
                onClick={() => { setSent(false); setEmail(""); }}
                className="w-full py-2.5 px-4 mb-2 rounded-xl border border-[#E8E6E1] dark:border-[#2A2C2D] text-xs sm:text-sm font-medium text-[#1E2021] dark:text-white hover:bg-[#FAF9F7] dark:hover:bg-[#222425] transition-colors"
              >
                Send another request
              </button>
            </>
          ) : (
            <>
              <h1 className="text-xl sm:text-2xl font-bold text-center text-[#1E2021] dark:text-white mb-2 font-display tracking-tight">
                Reset your password
              </h1>
              <p className="text-center text-xs sm:text-sm text-[#737373] dark:text-neutral-400 leading-relaxed mb-6">
                Enter your account email address. If recovery is available for your account, we will send a one-time reset link.
              </p>
              <form onSubmit={handleSubmit} className="space-y-4 mb-4" noValidate>
                <div>
                  <label htmlFor="reset-email" className="block text-xs font-medium text-[#525252] dark:text-neutral-300 mb-1.5">
                    Email address
                  </label>
                  <input
                    id="reset-email"
                    type="email"
                    required
                    autoComplete="email"
                    placeholder="you@company.com"
                    value={email}
                    onChange={e => setEmail(e.target.value)}
                    className="w-full rounded-xl border border-[#E8E6E1] dark:border-[#2A2C2D] bg-[#FAF9F7] dark:bg-[#222425] px-3.5 py-2.5 text-sm text-[#1E2021] dark:text-white outline-none focus:border-[#004D3B] dark:focus:border-[#B5F2C6]"
                  />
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
                  {busy ? "Sending…" : "Send reset link"}
                </button>
              </form>
            </>
          )}

          <Link
            href="/auth/signin"
            className="w-full py-2.5 px-4 rounded-xl bg-transparent hover:bg-[#FAF9F7] dark:hover:bg-[#222425] text-xs sm:text-sm font-medium text-[#737373] dark:text-neutral-400 hover:text-[#1E2021] dark:hover:text-white transition-colors flex items-center justify-center gap-2 outline-none"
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
