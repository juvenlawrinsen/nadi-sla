"use server";
import { api } from "@/lib/api";

export async function getPostmortem(id: number) {
  if (!Number.isSafeInteger(id) || id < 1) return { data: null, error: "Invalid incident." };
  return api.postmortem(id);
}
