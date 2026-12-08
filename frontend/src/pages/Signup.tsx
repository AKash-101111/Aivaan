import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { CheckCircle2, Eye, EyeOff, Loader2 } from "lucide-react";
import { AivaanLogo } from "../components/ui/AivaanLogo";
import { useAuth } from "../context/AuthContext";

export function Signup() {
  const { session, loading, signUpWithEmail, signInWithGoogle } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [verificationSent, setVerificationSent] = useState(false);

  if (!loading && session) {
    return <Navigate to="/chat" replace />;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!fullName.trim()) {
      setError("Please enter your full name.");
      return;
    }
    if (password.length < 6) {
      setError("Password must be at least 6 characters long.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    const { error: signupErr, needsEmailVerification } = await signUpWithEmail(
      fullName,
      email.trim(),
      password
    );
    setSubmitting(false);

    if (signupErr) {
      setError(signupErr);
      return;
    }

    if (needsEmailVerification) {
      setVerificationSent(true);
    } else {
      navigate("/chat", { replace: true });
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#FAFAFA] px-4 py-10 dark:bg-[#18181B]">
      <div className="w-full max-w-[440px] rounded-2xl border border-[#E4E4E7] bg-white p-8 shadow-sm dark:border-[#3F3F46] dark:bg-[#111113]">
        <div className="flex flex-col items-center text-center">
          <AivaanLogo size="md" />
          <h1 className="mt-3.5 text-xl font-semibold tracking-tight text-[#18181B] dark:text-[#FAFAFA]">
            Create your Aivaan account
          </h1>
          <p className="mt-1 text-xs text-[#71717A] dark:text-[#A1A1AA]">
            Discover. Learn. Explore.
          </p>
        </div>

        {verificationSent ? (
          <div className="mt-6 rounded-xl border border-[#16A34A]/30 bg-[#16A34A]/10 p-4 text-center">
            <CheckCircle2 className="mx-auto h-8 w-8 text-[#16A34A]" />
            <h2 className="mt-2 text-sm font-semibold text-[#18181B] dark:text-[#FAFAFA]">
              Check your email
            </h2>
            <p className="mt-1 text-xs text-[#71717A] dark:text-[#A1A1AA]">
              We sent a verification link to <strong>{email}</strong>. Click the link
              to activate your account, then sign in.
            </p>
            <Link
              to="/login"
              className="mt-4 inline-flex rounded-xl bg-[#6366F1] px-4 py-2 text-xs font-medium text-white hover:bg-[#4F46E5]"
            >
              Back to Sign in
            </Link>
          </div>
        ) : (
          <>
            {error && (
              <div
                role="alert"
                className="mt-5 rounded-xl border border-[#DC2626]/30 bg-[#DC2626]/10 px-3.5 py-2.5 text-xs text-[#DC2626]"
              >
                {error}
              </div>
            )}

            <div className="mt-6">
              <button
                type="button"
                onClick={async () => {
                  const { error: err } = await signInWithGoogle();
                  if (err) setError(err);
                }}
                className="flex w-full items-center justify-center gap-2.5 rounded-xl border border-[#E4E4E7] bg-white px-4 py-2.5 text-sm font-medium text-[#18181B] transition hover:bg-[#F8F9FA] dark:border-[#3F3F46] dark:bg-[#27272A] dark:text-[#FAFAFA] dark:hover:bg-[#3F3F46]/60"
              >
                <span>Continue with Google</span>
              </button>
            </div>

            <div className="my-5 flex items-center gap-3">
              <div className="h-px flex-1 bg-[#E4E4E7] dark:bg-[#3F3F46]" />
              <span className="text-[11px] font-medium uppercase tracking-wider text-[#71717A] dark:text-[#A1A1AA]">
                OR
              </span>
              <div className="h-px flex-1 bg-[#E4E4E7] dark:bg-[#3F3F46]" />
            </div>

            <form onSubmit={handleSubmit} className="space-y-3.5">
              <div>
                <label
                  htmlFor="signup-name"
                  className="block text-xs font-medium text-[#18181B] dark:text-[#FAFAFA]"
                >
                  Full name
                </label>
                <input
                  id="signup-name"
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Enter your full name"
                  className="mt-1.5 w-full rounded-xl border border-[#E4E4E7] bg-white px-3.5 py-2.5 text-sm text-[#18181B] placeholder-[#71717A] focus:border-[#6366F1] focus:outline-none focus:ring-2 focus:ring-[#6366F1]/20 dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA] dark:placeholder-[#A1A1AA]"
                />
              </div>

              <div>
                <label
                  htmlFor="signup-email"
                  className="block text-xs font-medium text-[#18181B] dark:text-[#FAFAFA]"
                >
                  Email address
                </label>
                <input
                  id="signup-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="Enter your email"
                  className="mt-1.5 w-full rounded-xl border border-[#E4E4E7] bg-white px-3.5 py-2.5 text-sm text-[#18181B] placeholder-[#71717A] focus:border-[#6366F1] focus:outline-none focus:ring-2 focus:ring-[#6366F1]/20 dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA] dark:placeholder-[#A1A1AA]"
                />
              </div>

              <div>
                <label
                  htmlFor="signup-password"
                  className="block text-xs font-medium text-[#18181B] dark:text-[#FAFAFA]"
                >
                  Password
                </label>
                <div className="relative mt-1.5">
                  <input
                    id="signup-password"
                    type={showPassword ? "text" : "password"}
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="At least 6 characters"
                    className="w-full rounded-xl border border-[#E4E4E7] bg-white py-2.5 pl-3.5 pr-10 text-sm text-[#18181B] placeholder-[#71717A] focus:border-[#6366F1] focus:outline-none focus:ring-2 focus:ring-[#6366F1]/20 dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA] dark:placeholder-[#A1A1AA]"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    className="absolute inset-y-0 right-0 flex items-center pr-3 text-[#71717A]"
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              <div>
                <label
                  htmlFor="signup-confirm"
                  className="block text-xs font-medium text-[#18181B] dark:text-[#FAFAFA]"
                >
                  Confirm password
                </label>
                <input
                  id="signup-confirm"
                  type={showPassword ? "text" : "password"}
                  required
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter your password"
                  className="mt-1.5 w-full rounded-xl border border-[#E4E4E7] bg-white px-3.5 py-2.5 text-sm text-[#18181B] placeholder-[#71717A] focus:border-[#6366F1] focus:outline-none focus:ring-2 focus:ring-[#6366F1]/20 dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA] dark:placeholder-[#A1A1AA]"
                />
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#6366F1] px-4 py-2.5 text-sm font-medium text-white transition hover:bg-[#4F46E5] disabled:opacity-60"
              >
                {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                <span>Create account</span>
              </button>
            </form>
          </>
        )}

        <p className="mt-5 text-center text-xs text-[#71717A] dark:text-[#A1A1AA]">
          Already have an account?{" "}
          <Link
            to="/login"
            className="font-semibold text-[#18181B] hover:text-[#6366F1] dark:text-[#FAFAFA] dark:hover:text-[#818CF8]"
          >
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
