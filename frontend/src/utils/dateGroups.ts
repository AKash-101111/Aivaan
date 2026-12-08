import type { ChatSession } from "../types";

export interface GroupedChats {
  label: "Today" | "Yesterday" | "Previous 7 Days" | "Older";
  items: ChatSession[];
}

export function groupChatsByDate(chats: ChatSession[]): GroupedChats[] {
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startOfYesterday = new Date(startOfToday);
  startOfYesterday.setDate(startOfYesterday.getDate() - 1);
  const startOf7Days = new Date(startOfToday);
  startOf7Days.setDate(startOf7Days.getDate() - 7);

  const buckets: Record<GroupedChats["label"], ChatSession[]> = {
    Today: [],
    Yesterday: [],
    "Previous 7 Days": [],
    Older: [],
  };

  for (const chat of chats) {
    const updated = new Date(chat.updated_at);
    if (updated >= startOfToday) {
      buckets.Today.push(chat);
    } else if (updated >= startOfYesterday) {
      buckets.Yesterday.push(chat);
    } else if (updated >= startOf7Days) {
      buckets["Previous 7 Days"].push(chat);
    } else {
      buckets.Older.push(chat);
    }
  }

  const order: GroupedChats["label"][] = [
    "Today",
    "Yesterday",
    "Previous 7 Days",
    "Older",
  ];

  return order
    .filter((label) => buckets[label].length > 0)
    .map((label) => ({ label, items: buckets[label] }));
}
