import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, Loader2 } from "lucide-react";
import { AivaanLogo } from "../components/ui/AivaanLogo";
import { useAuth } from "../context/AuthContext";

export function ResetPassword() {
  const { updatePassword } = useAuth();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }
    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    const { error: err } = await updatePassword(password);
    setSubmitting(false);
    if (err) {
      setError(err);
    } else {
      setDone(true);
      setTimeout(() => navigate("/chat", { replace: true }), 1500);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#FAFAFA] px-4 py-10 dark:bg-[#18181B]">
      <div className="w-full max-w-[420px] rounded-2xl border border-[#E4E4E7] bg-white p-8 shadow-sm dark:border-[#3F3F46] dark:bg-[#111113]">
        <div className="flex flex-col items-center text-center">
          <AivaanLogo size="md" />
          <h1 className="mt-4 text-lg font-semibold text-[#18181B] dark:text-[#FAFAFA]">
            Set a new password
          </h1>
        </div>

        {done ? (
          <div className="mt-6 rounded-xl border border-[#16A34A]/30 bg-[#16A34A]/10 p-4 text-center">
            <CheckCircle2 className="mx-auto h-7 w-7 text-[#16A34A]" />
            <p className="mt-2 text-xs text-[#18181B] dark:text-[#FAFAFA]">
              Password updated! Redirecting to Aivaan...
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
                htmlFor="new-password"
                className="block text-xs font-medium text-[#18181B] dark:text-[#FAFAFA]"
              >
                New password
              </label>
              <input
                id="new-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 6 characters"
                className="mt-1.5 w-full rounded-xl border border-[#E4E4E7] bg-white px-3.5 py-2.5 text-sm text-[#18181B] focus:border-[#6366F1] focus:outline-none dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA]"
              />
            </div>

            <div>
              <label
                htmlFor="confirm-new-password"
                className="block text-xs font-medium text-[#18181B] dark:text-[#FAFAFA]"
              >
                Confirm new password
              </label>
              <input
                id="confirm-new-password"
                type="password"
                required
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                placeholder="Re-enter password"
                className="mt-1.5 w-full rounded-xl border border-[#E4E4E7] bg-white px-3.5 py-2.5 text-sm text-[#18181B] focus:border-[#6366F1] focus:outline-none dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA]"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#6366F1] px-4 py-2.5 text-sm font-medium text-white transition hover:bg-[#4F46E5] disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>Update password</span>
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
