import { Brain, Code2, Globe, Lightbulb } from "lucide-react";

interface WelcomeScreenProps {
  userName: string;
  onSelectSuggestion: (prompt: string) => void;
}

const SUGGESTIONS = [
  {
    title: "Write code",
    prompt: "Write a clean Python function to implement binary search with time complexity explanation.",
    icon: Code2,
  },
  {
    title: "Learn something",
    prompt: "Explain how HTTPS and TLS encryption keep web communication secure in simple terms.",
    icon: Brain,
  },
  {
    title: "Explore knowledge",
    prompt: "Compare REST APIs and GraphQL, including when to choose each architecture.",
    icon: Globe,
  },
  {
    title: "Brainstorm ideas",
    prompt: "Brainstorm 5 practical full-stack portfolio project ideas for a computer science student.",
    icon: Lightbulb,
  },
];

export function WelcomeScreen({ userName, onSelectSuggestion }: WelcomeScreenProps) {
  const firstName = userName.trim().split(/\s+/)[0] || "there";

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center px-4 py-8">
      <h1 className="text-3xl font-semibold tracking-tight text-[#818CF8] sm:text-4xl">
        Hello, {firstName}.
      </h1>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-[#18181B] dark:text-[#FAFAFA]">
        What would you like to explore?
      </p>

      <div className="mt-7 grid grid-cols-1 gap-3 sm:grid-cols-2">
        {SUGGESTIONS.map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.title}
              type="button"
              onClick={() => onSelectSuggestion(item.prompt)}
              className="group flex flex-col items-start rounded-2xl border border-[#E4E4E7] bg-white p-4 text-left transition hover:border-[#6366F1]/50 hover:bg-[#F8F9FA] dark:border-[#3F3F46] dark:bg-[#27272A]/60 dark:hover:border-[#818CF8]/50 dark:hover:bg-[#27272A]"
            >
              <Icon className="h-4 w-4 text-[#6366F1] dark:text-[#818CF8]" />
              <span className="mt-2.5 text-sm font-medium text-[#18181B] dark:text-[#FAFAFA]">
                {item.title}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
