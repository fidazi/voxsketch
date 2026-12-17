import type { FacialSession } from "../types/session";
import type { AttributeState, FacialAttributes, GeneratedImage, Recording, Transcript, WorkflowState } from "../types/workflow";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: { ...(options?.body instanceof FormData ? {} : { "Content-Type": "application/json" }), ...options?.headers },
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    const detail = error?.message ?? error?.detail;
    const code = typeof error?.error === "string" ? error.error : null;
    const message = typeof detail === "string" ? detail : Array.isArray(detail)
      ? detail.map((item: { loc?: string[]; msg?: string }) => `${item.loc?.join(".")}: ${item.msg}`).join("; ")
      : `Request failed (${response.status})`;
    throw new Error(code ? `[${code}] ${message}` : message);
  }
  return response.json() as Promise<T>;
}

export const sessionApi = {
  list: () => request<FacialSession[]>("/sessions"),
  create: () => request<FacialSession>("/sessions", { method: "POST", body: "{}" }),
};

export const fileUrl = (path: string) => `${API_URL}${path}`;
const base = (id: string) => `/sessions/${encodeURIComponent(id)}`;
export const workflowApi = {
  state: (id: string) => request<WorkflowState>(`${base(id)}/workflow`),
  upload: (id: string, blob: Blob) => {
    const mime = blob.type.split(";")[0];
    const extension = mime.includes("mp4") ? "mp4" : mime.includes("ogg") ? "ogg" : mime.includes("wav") ? "wav" : "webm";
    if (blob.size < 512) throw new Error("Recording is too short to upload. Record a longer spoken description and try again.");
    const filename = `recording.${extension}`;
    console.info("[Audio] Uploading", { size: blob.size, mimeType: blob.type || "unknown", filename });
    const data = new FormData(); data.append("file", blob, filename);
    return request<Recording>(`${base(id)}/recordings`, { method: "POST", body: data });
  },
  transcribe: (id: string, recording: string) => request<Transcript>(`${base(id)}/recordings/${recording}/transcribe`, { method: "POST" }),
  saveTranscript: (id: string, transcript: string, text: string) => request<Transcript>(`${base(id)}/transcripts/${transcript}`, { method: "PUT", body: JSON.stringify({ corrected_text: text }) }),
  confirmTranscript: (id: string, transcript: string) => request<Transcript>(`${base(id)}/transcripts/${transcript}/confirm`, { method: "POST" }),
  extract: (id: string) => request<AttributeState>(`${base(id)}/extract-attributes`, { method: "POST" }),
  saveAttributes: (id: string, attributes: FacialAttributes, resolve: boolean) => request<AttributeState>(`${base(id)}/attributes`, { method: "PUT", body: JSON.stringify({ attributes, resolve_conflicts: resolve }) }),
  confirmAttributes: (id: string) => request<AttributeState>(`${base(id)}/attributes/confirm`, { method: "POST" }),
  generate: (id: string) => request<GeneratedImage>(`${base(id)}/generate`, { method: "POST" }),
};
