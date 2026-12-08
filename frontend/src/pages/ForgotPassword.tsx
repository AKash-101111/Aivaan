import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, CheckCircle2, Loader2 } from "lucide-react";
import { AivaanLogo } from "../components/ui/AivaanLogo";
import { useAuth } from "../context/AuthContext";

export function ForgotPassword() {
  const { sendPasswordReset } = useAuth();
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    const { error: resetErr } = await sendPasswordReset(email.trim());
    setSubmitting(false);
    if (resetErr) {
      setError(resetErr);
    } else {
      setSent(true);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#FAFAFA] px-4 py-10 dark:bg-[#18181B]">
      <div className="w-full max-w-[420px] rounded-2xl border border-[#E4E4E7] bg-white p-8 shadow-sm dark:border-[#3F3F46] dark:bg-[#111113]">
        <div className="flex flex-col items-center text-center">
          <AivaanLogo size="md" />
          <h1 className="mt-4 text-lg font-semibold text-[#18181B] dark:text-[#FAFAFA]">
            Reset your password
          </h1>
          <p className="mt-1 text-xs text-[#71717A] dark:text-[#A1A1AA]">
            Enter your email address and we&apos;ll send you a reset link.
          </p>
        </div>

        {sent ? (
          <div className="mt-6 rounded-xl border border-[#16A34A]/30 bg-[#16A34A]/10 p-4 text-center">
            <CheckCircle2 className="mx-auto h-7 w-7 text-[#16A34A]" />
            <p className="mt-2 text-xs text-[#18181B] dark:text-[#FAFAFA]">
              Password reset email sent to <strong>{email}</strong>.
            </p>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            {error && (
              <div className="rounded-xl border border-[#DC2626]/30 bg-[#DC2626]/10 px-3.5 py-2.5 text-xs text-[#DC2626]">
                {error}
              </div>
            )}
            <div>
              <label
                htmlFor="forgot-email"
                className="block text-xs font-medium text-[#18181B] dark:text-[#FAFAFA]"
              >
                Email address
              </label>
              <input
                id="forgot-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Enter your email"
                className="mt-1.5 w-full rounded-xl border border-[#E4E4E7] bg-white px-3.5 py-2.5 text-sm text-[#18181B] placeholder-[#71717A] focus:border-[#6366F1] focus:outline-none focus:ring-2 focus:ring-[#6366F1]/20 dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA]"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#6366F1] px-4 py-2.5 text-sm font-medium text-white transition hover:bg-[#4F46E5] disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>Send reset link</span>
            </button>
          </form>
        )}

        <div className="mt-5 text-center">
          <Link
            to="/login"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-[#71717A] hover:text-[#18181B] dark:text-[#A1A1AA] dark:hover:text-[#FAFAFA]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back to Sign in</span>
          </Link>
        </div>
      </div>
    </div>
  );
}
