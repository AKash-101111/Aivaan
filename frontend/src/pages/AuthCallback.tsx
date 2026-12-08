import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { supabase } from "../services/supabase";

export function AuthCallback() {
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function handleCallback() {
      if (!supabase) {
        navigate("/login", { replace: true });
        return;
      }

      const params = new URLSearchParams(window.location.search);
      const code = params.get("code");
      const errDesc = params.get("error_description");
      if (errDesc) {
        if (active) setError(errDesc);
        return;
      }

      if (code) {
        const { error: exchangeErr } = await supabase.auth.exchangeCodeForSession(code);
        if (exchangeErr && active) {
          setError(exchangeErr.message);
          return;
        }
      }

      const { data } = await supabase.auth.getSession();
      if (!active) return;
      if (data.session) {
        navigate("/chat", { replace: true });
      } else {
        navigate("/login", { replace: true });
      }
    }

    handleCallback();
    return () => {
      active = false;
    };
  }, [navigate]);

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-white px-4 dark:bg-[#18181B]">
      {error ? (
        <div className="max-w-sm rounded-2xl border border-[#DC2626]/30 bg-[#DC2626]/10 p-5 text-center">
          <p className="text-sm font-medium text-[#DC2626]">Authentication failed</p>
          <p className="mt-1 text-xs text-[#71717A] dark:text-[#A1A1AA]">{error}</p>
          <button
            type="button"
            onClick={() => navigate("/login", { replace: true })}
            className="mt-4 rounded-xl bg-[#6366F1] px-4 py-2 text-xs font-medium text-white hover:bg-[#4F46E5]"
          >
            Return to Login
          </button>
        </div>
      ) : (
        <div className="flex flex-col items-center gap-3">
          <Loader2 className="h-7 w-7 animate-spin text-[#6366F1]" />
          <p className="text-sm text-[#71717A] dark:text-[#A1A1AA]">
            Completing sign in...
          </p>
        </div>
      )}
    </div>
  );
}
