import { useEffect, useState } from "react";
import * as api from "./api";
import { StepCard, DownloadLink, PrimaryButton } from "./components/StepCard";
import SubtitleEditor from "./components/SubtitleEditor";
import ProgressBar from "./components/ProgressBar";
import LogsPanel from "./components/LogsPanel";

const FILES_BASE = ""; // files are served at /files/... via the vite proxy

export default function App() {
  const [darkMode, setDarkMode] = useState(
    () => window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false
  );

  const [jobId, setJobId] = useState(null);
  const [filename, setFilename] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);

  const [chineseSubs, setChineseSubs] = useState([]);
  const [transcribing, setTranscribing] = useState(false);

  const [khmerSubs, setKhmerSubs] = useState([]);
  const [translating, setTranslating] = useState(false);

  const [ttsSubs, setTtsSubs] = useState([]);
  const [failedIndices, setFailedIndices] = useState([]);
  const [generatingTts, setGeneratingTts] = useState(false);

  const [mp3Url, setMp3Url] = useState(null);
  const [merging, setMerging] = useState(false);

  const [videoUrl, setVideoUrl] = useState(null);
  const [exporting, setExporting] = useState(false);

  const [logs, setLogs] = useState([]);
  const [error, setError] = useState(null);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
  }, [darkMode]);

  async function refreshLogs(id) {
    try {
      const res = await api.getLogs(id);
      setLogs(res.logs || []);
    } catch {
      /* non-fatal */
    }
  }

  function reset() {
    setJobId(null);
    setFilename("");
    setChineseSubs([]);
    setKhmerSubs([]);
    setTtsSubs([]);
    setFailedIndices([]);
    setMp3Url(null);
    setVideoUrl(null);
    setLogs([]);
    setError(null);
  }

  async function handleFileSelect(file) {
    if (!file) return;
    reset();
    setUploading(true);
    setUploadProgress(0);
    try {
      const res = await api.uploadVideo(file, setUploadProgress);
      setJobId(res.job_id);
      setFilename(res.filename);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  }

  async function handleTranscribe() {
    setTranscribing(true);
    setError(null);
    try {
      const res = await api.transcribe(jobId);
      setChineseSubs(res.subtitles);
      refreshLogs(jobId);
    } catch (err) {
      setError(err.message);
    } finally {
      setTranscribing(false);
    }
  }

  async function handleTranslate() {
    setTranslating(true);
    setError(null);
    try {
      const res = await api.translateSubtitles(jobId);
      setKhmerSubs(res.subtitles);
      refreshLogs(jobId);
    } catch (err) {
      setError(err.message);
    } finally {
      setTranslating(false);
    }
  }

  function handleKhmerTextChange(index, newText) {
    setKhmerSubs((prev) =>
      prev.map((s) => (s.index === index ? { ...s, text: newText } : s))
    );
  }

  function khmerSubsToSrt(subs) {
    // Rebuild a minimal SRT string client-side to send edits back as srt_override
    return subs
      .map((s) => {
        const fmt = (ms) => {
          const h = String(Math.floor(ms / 3600000)).padStart(2, "0");
          const m = String(Math.floor((ms % 3600000) / 60000)).padStart(2, "0");
          const sec = String(Math.floor((ms % 60000) / 1000)).padStart(2, "0");
          const millis = String(ms % 1000).padStart(3, "0");
          return `${h}:${m}:${sec},${millis}`;
        };
        return `${s.index}\n${fmt(s.start_ms)} --> ${fmt(s.end_ms)}\n${s.text}`;
      })
      .join("\n\n");
  }

  async function handleGenerateTts(onlyIndices) {
    setGeneratingTts(true);
    setError(null);
    try {
      const srtOverride = khmerSubsToSrt(khmerSubs);
      const res = await api.generateTts(jobId, {
        srtOverride: onlyIndices ? undefined : srtOverride,
        indices: onlyIndices,
      });
      // merge results into ttsSubs, preserving order
      setTtsSubs((prev) => {
        const byIndex = new Map(res.subtitles.map((s) => [s.index, s]));
        if (!onlyIndices || prev.length === 0) {
          return res.subtitles;
        }
        return prev.map((s) => byIndex.get(s.index) || s);
      });
      setFailedIndices(res.failed_indices || []);
      refreshLogs(jobId);
    } catch (err) {
      setError(err.message);
    } finally {
      setGeneratingTts(false);
    }
  }

  async function handleMerge() {
    setMerging(true);
    setError(null);
    try {
      const res = await api.mergeAudio(jobId);
      setMp3Url(res.mp3_url);
      refreshLogs(jobId);
    } catch (err) {
      setError(err.message);
    } finally {
      setMerging(false);
    }
  }

  async function handleExport() {
    setExporting(true);
    setError(null);
    try {
      const res = await api.exportVideo(jobId, true);
      setVideoUrl(res.video_url);
      refreshLogs(jobId);
    } catch (err) {
      setError(err.message);
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-950 text-gray-900 dark:text-gray-100">
      <header className="border-b border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
        <div className="max-w-3xl mx-auto px-4 py-4 flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold">中文 → ខ្មែរ Dubbing Tool</h1>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Chinese speech → Khmer dubbed video
            </p>
          </div>
          <button
            onClick={() => setDarkMode((d) => !d)}
            className="text-sm px-3 py-1.5 rounded-md border border-gray-200 dark:border-gray-700 hover:bg-gray-100 dark:hover:bg-gray-800"
          >
            {darkMode ? "☀️ Light" : "🌙 Dark"}
          </button>
        </div>
      </header>

      <main className="max-w-3xl mx-auto px-4 py-6">
        {error && (
          <div className="mb-4 p-3 rounded-lg bg-red-50 dark:bg-red-950 text-red-700 dark:text-red-300 text-sm border border-red-200 dark:border-red-900">
            {error}
          </div>
        )}

        {/* Step 1: Upload */}
        <StepCard title="1. Upload video" subtitle="mp4, mov, or mkv">
          <input
            type="file"
            accept=".mp4,.mov,.mkv,video/mp4,video/quicktime,video/x-matroska"
            onChange={(e) => handleFileSelect(e.target.files?.[0])}
            className="block w-full text-sm text-gray-600 dark:text-gray-300 file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:bg-indigo-600 file:text-white hover:file:bg-indigo-700"
          />
          {uploading && (
            <div className="mt-3">
              <ProgressBar progress={uploadProgress} message="Uploading" />
            </div>
          )}
          {jobId && !uploading && (
            <p className="mt-3 text-sm text-green-700 dark:text-green-400">
              ✓ Uploaded <span className="font-mono">{filename}</span> (job {jobId})
            </p>
          )}
        </StepCard>

        {/* Step 2+3: Transcribe */}
        <StepCard
          title="2. Chinese speech recognition"
          subtitle="Extract audio and transcribe with Faster-Whisper"
          active={!!jobId}
        >
          <div className="flex items-center gap-3 mb-3">
            <PrimaryButton onClick={handleTranscribe} disabled={!jobId || transcribing}>
              {transcribing ? "Transcribing…" : "Transcribe"}
            </PrimaryButton>
            <DownloadLink href={jobId ? `/files/output/${jobId}/video.srt` : null}>
              Chinese SRT
            </DownloadLink>
          </div>
          <SubtitleEditor subtitles={chineseSubs} editable={false} />
        </StepCard>

        {/* Step 4: Translate */}
        <StepCard
          title="3. Translate to Khmer"
          subtitle="Powered by Google Gemini — edit lines below before generating voice"
          active={chineseSubs.length > 0}
        >
          <div className="flex items-center gap-3 mb-3">
            <PrimaryButton onClick={handleTranslate} disabled={translating}>
              {translating ? "Translating…" : "Translate"}
            </PrimaryButton>
            <DownloadLink href={jobId ? `/files/output/${jobId}/khmer.srt` : null}>
              Khmer SRT
            </DownloadLink>
          </div>
          <SubtitleEditor
            subtitles={khmerSubs}
            editable
            onChangeText={handleKhmerTextChange}
          />
        </StepCard>

        {/* Step 5+6: TTS */}
        <StepCard
          title="4. Generate Khmer voice"
          subtitle="Each line is synthesized and fit to its subtitle's timing"
          active={khmerSubs.length > 0}
        >
          <div className="flex items-center gap-3 mb-3 flex-wrap">
            <PrimaryButton onClick={() => handleGenerateTts()} disabled={generatingTts}>
              {generatingTts ? "Generating…" : "Generate voice"}
            </PrimaryButton>
            {failedIndices.length > 0 && (
              <PrimaryButton
                onClick={() => handleGenerateTts(failedIndices)}
                disabled={generatingTts}
              >
                Retry {failedIndices.length} failed
              </PrimaryButton>
            )}
          </div>
          <SubtitleEditor
            subtitles={ttsSubs}
            editable={false}
            showAudio
            onRetry={(index) => handleGenerateTts([index])}
          />
        </StepCard>

        {/* Step 7: Merge */}
        <StepCard
          title="5. Merge into final track"
          subtitle="Places each clip on the original timeline"
          active={ttsSubs.length > 0}
        >
          <div className="flex items-center gap-3 mb-3">
            <PrimaryButton onClick={handleMerge} disabled={merging}>
              {merging ? "Merging…" : "Merge audio"}
            </PrimaryButton>
            <DownloadLink href={mp3Url}>khmer.mp3</DownloadLink>
          </div>
          {mp3Url && <audio className="w-full" controls src={mp3Url} />}
        </StepCard>

        {/* Step 8: Export video */}
        <StepCard
          title="6. Export dubbed video (optional)"
          subtitle="Replace the original audio track with the Khmer dub"
          active={!!mp3Url}
        >
          <div className="flex items-center gap-3">
            <PrimaryButton onClick={handleExport} disabled={exporting}>
              {exporting ? "Exporting…" : "Export video"}
            </PrimaryButton>
            <DownloadLink href={videoUrl}>dubbed_video.mp4</DownloadLink>
          </div>
          {videoUrl && (
            <video className="w-full mt-3 rounded-lg" controls src={videoUrl} />
          )}
        </StepCard>

        <LogsPanel logs={logs} />
      </main>
    </div>
  );
}
