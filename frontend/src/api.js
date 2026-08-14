// Small wrapper around the backend REST API.
// All requests go through the /api proxy configured in vite.config.js,
// which forwards to the FastAPI server on :8000.

const BASE = "/api";

async function handle(res) {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      /* ignore parse errors */
    }
    throw new Error(detail);
  }
  return res.json();
}

export async function uploadVideo(file, onProgress) {
  const form = new FormData();
  form.append("file", file);

  // Use XHR instead of fetch so we can report upload progress.
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${BASE}/upload`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) {
        onProgress(Math.round((e.loaded / e.total) * 100));
      }
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(JSON.parse(xhr.responseText));
      } else {
        reject(new Error(`Upload failed: ${xhr.statusText}`));
      }
    };
    xhr.onerror = () => reject(new Error("Upload failed"));
    xhr.send(form);
  });
}

export async function transcribe(jobId) {
  const res = await fetch(`${BASE}/transcribe?job_id=${encodeURIComponent(jobId)}`, {
    method: "POST",
  });
  return handle(res);
}

export async function translateSubtitles(jobId, srtOverride) {
  const res = await fetch(`${BASE}/translate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ job_id: jobId, srt_override: srtOverride || null }),
  });
  return handle(res);
}

export async function generateTts(jobId, { srtOverride, indices } = {}) {
  const res = await fetch(`${BASE}/tts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      job_id: jobId,
      srt_override: srtOverride || null,
      indices: indices || null,
    }),
  });
  return handle(res);
}

export async function mergeAudio(jobId) {
  const res = await fetch(`${BASE}/merge`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ job_id: jobId }),
  });
  return handle(res);
}

export async function exportVideo(jobId, replaceAudio = true) {
  const res = await fetch(`${BASE}/export`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ job_id: jobId, replace_audio: replaceAudio }),
  });
  return handle(res);
}

export async function getStatus(jobId) {
  const res = await fetch(`${BASE}/status?job_id=${encodeURIComponent(jobId)}`);
  return handle(res);
}

export async function getLogs(jobId) {
  const res = await fetch(`${BASE}/logs?job_id=${encodeURIComponent(jobId)}`);
  return handle(res);
}
