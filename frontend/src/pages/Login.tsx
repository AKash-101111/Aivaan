import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Loader2 } from "lucide-react";
import { AivaanLogo } from "../components/ui/AivaanLogo";
import { useAuth } from "../context/AuthContext";

function GoogleIcon() {
  return (
    <svg className="h-4 w-4" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
      />
    </svg>
  );
}

export function Login() {
  const { session, loading, signInWithEmail, signInWithGoogle, isConfigured } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!loading && session) {
    return <Navigate to="/chat" replace />;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!email.trim() || !password) {
      setError("Please enter both your email address and password.");
      return;
    }
    setSubmitting(true);
    const { error: authError } = await signInWithEmail(email.trim(), password);
    setSubmitting(false);
    if (authError) {
      setError(authError);
    } else {
      navigate("/chat", { replace: true });
    }
  };

  const handleGoogle = async () => {
    setError(null);
    setGoogleLoading(true);
    const { error: oauthError } = await signInWithGoogle();
    if (oauthError) {
      setError(oauthError);
      setGoogleLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#FAFAFA] px-4 py-10 dark:bg-[#18181B]">
      <div className="w-full max-w-[440px] rounded-2xl border border-[#E4E4E7] bg-white p-8 shadow-sm dark:border-[#3F3F46] dark:bg-[#111113]">
        <div className="flex flex-col items-center text-center">
          <AivaanLogo size="md" />
          <h1 className="mt-3.5 text-xl font-semibold tracking-tight text-[#18181B] dark:text-[#FAFAFA]">
            Aivaan
          </h1>
          <p className="mt-1 text-xs text-[#71717A] dark:text-[#A1A1AA]">
            Discover. Learn. Explore.
          </p>

          <h2 className="mt-5 text-lg font-semibold text-[#18181B] dark:text-[#FAFAFA]">
            Welcome back
          </h2>
          <p className="mt-1 text-sm text-[#71717A] dark:text-[#A1A1AA]">
            Sign in to continue your journey.
          </p>
        </div>

        {!isConfigured && (
          <div className="mt-5 rounded-xl border border-[#D97706]/30 bg-[#D97706]/10 px-3.5 py-2.5 text-xs text-[#D97706]">
            Supabase environment variables are not configured yet. Add{" "}
            <code>VITE_SUPABASE_URL</code> and{" "}
            <code>VITE_SUPABASE_PUBLISHABLE_KEY</code> to{" "}
            <code>frontend/.env</code>.
          </div>
        )}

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
            onClick={handleGoogle}
            disabled={googleLoading || submitting}
            className="flex w-full items-center justify-center gap-2.5 rounded-xl border border-[#E4E4E7] bg-white px-4 py-2.5 text-sm font-medium text-[#18181B] transition hover:bg-[#F8F9FA] focus:outline-none focus:ring-2 focus:ring-[#6366F1]/40 disabled:opacity-60 dark:border-[#3F3F46] dark:bg-[#27272A] dark:text-[#FAFAFA] dark:hover:bg-[#3F3F46]/60"
          >
            {googleLoading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <GoogleIcon />
            )}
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

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="login-email"
              className="block text-xs font-medium text-[#18181B] dark:text-[#FAFAFA]"
            >
              Email address
            </label>
            <input
              id="login-email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Enter your email"
              className="mt-1.5 w-full rounded-xl border border-[#E4E4E7] bg-white px-3.5 py-2.5 text-sm text-[#18181B] placeholder-[#71717A] transition focus:border-[#6366F1] focus:outline-none focus:ring-2 focus:ring-[#6366F1]/20 dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA] dark:placeholder-[#A1A1AA]"
            />
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="block text-xs font-medium text-[#18181B] dark:text-[#FAFAFA]"
            >
              Password
            </label>
            <div className="relative mt-1.5">
              <input
                id="login-password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                className="w-full rounded-xl border border-[#E4E4E7] bg-white py-2.5 pl-3.5 pr-10 text-sm text-[#18181B] placeholder-[#71717A] transition focus:border-[#6366F1] focus:outline-none focus:ring-2 focus:ring-[#6366F1]/20 dark:border-[#3F3F46] dark:bg-[#18181B] dark:text-[#FAFAFA] dark:placeholder-[#A1A1AA]"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                className="absolute inset-y-0 right-0 flex items-center pr-3 text-[#71717A] hover:text-[#18181B] dark:text-[#A1A1AA] dark:hover:text-[#FAFAFA]"
              >
                {showPassword ? (
                  <EyeOff className="h-4 w-4" />
                ) : (
                  <Eye className="h-4 w-4" />
                )}
              </button>
            </div>
            <div className="mt-1.5 flex justify-end">
              <Link
                to="/forgot-password"
                className="text-xs font-medium text-[#6366F1] hover:text-[#4F46E5] dark:text-[#818CF8]"
              >
                Forgot password?
              </Link>
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting || googleLoading}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#6366F1] px-4 py-2.5 text-sm font-medium text-white transition hover:bg-[#4F46E5] focus:outline-none focus:ring-2 focus:ring-[#6366F1]/40 disabled:opacity-60"
          >
            {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
            <span>Sign in</span>
          </button>
        </form>

        <p className="mt-5 text-center text-xs text-[#71717A] dark:text-[#A1A1AA]">
          Don&apos;t have an account?{" "}
          <Link
            to="/signup"
            className="font-semibold text-[#18181B] hover:text-[#6366F1] dark:text-[#FAFAFA] dark:hover:text-[#818CF8]"
          >
            Sign up
          </Link>
        </p>
      </div>
    </div>
  );
}
