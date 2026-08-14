function msToTimestamp(ms) {
  const h = String(Math.floor(ms / 3600000)).padStart(2, "0");
  const m = String(Math.floor((ms % 3600000) / 60000)).padStart(2, "0");
  const s = String(Math.floor((ms % 60000) / 1000)).padStart(2, "0");
  const millis = String(ms % 1000).padStart(3, "0");
  return `${h}:${m}:${s},${millis}`;
}

/**
 * Editable subtitle table.
 *
 * props:
 *  - subtitles: [{ index, start_ms, end_ms, text, audio_url?, speed_factor?, status? }]
 *  - editable: boolean
 *  - onChangeText(index, newText)
 *  - onRetry(index)  -- optional, shows a "Retry" button per row (failed clips)
 *  - showAudio: boolean -- show inline audio preview per row
 */
export default function SubtitleEditor({
  subtitles,
  editable = false,
  onChangeText,
  onRetry,
  showAudio = false,
}) {
  if (!subtitles || subtitles.length === 0) {
    return <p className="text-gray-500 dark:text-gray-400 text-sm">No subtitles yet.</p>;
  }

  return (
    <div className="border border-gray-200 dark:border-gray-800 rounded-lg overflow-hidden">
      <div className="max-h-96 overflow-y-auto divide-y divide-gray-100 dark:divide-gray-800">
        {subtitles.map((sub) => (
          <div
            key={sub.index}
            className="flex items-start gap-3 p-3 bg-white dark:bg-gray-900 hover:bg-gray-50 dark:hover:bg-gray-800/60"
          >
            <div className="w-28 shrink-0 text-xs font-mono text-gray-400 dark:text-gray-500 pt-1">
              #{sub.index}
              <br />
              {msToTimestamp(sub.start_ms)}
              <br />
              <span className="text-gray-300 dark:text-gray-600">→</span>{" "}
              {msToTimestamp(sub.end_ms)}
            </div>

            <div className="flex-1 min-w-0">
              {editable ? (
                <textarea
                  className="w-full text-sm rounded-md border border-gray-200 dark:border-gray-700 bg-transparent px-2 py-1 resize-none focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  rows={2}
                  value={sub.text}
                  onChange={(e) => onChangeText?.(sub.index, e.target.value)}
                />
              ) : (
                <p className="text-sm text-gray-800 dark:text-gray-100 whitespace-pre-wrap">
                  {sub.text}
                </p>
              )}

              <div className="flex items-center gap-2 mt-1 flex-wrap">
                {sub.speed_factor && sub.speed_factor !== 1 && (
                  <span className="text-xs px-1.5 py-0.5 rounded bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-300">
                    {sub.speed_factor.toFixed(2)}x speed
                  </span>
                )}
                {sub.status === "failed" && (
                  <span className="text-xs px-1.5 py-0.5 rounded bg-red-100 dark:bg-red-900/40 text-red-700 dark:text-red-300">
                    failed to fit timing
                  </span>
                )}
                {onRetry && sub.status === "failed" && (
                  <button
                    onClick={() => onRetry(sub.index)}
                    className="text-xs px-2 py-0.5 rounded bg-indigo-600 text-white hover:bg-indigo-700"
                  >
                    Retry
                  </button>
                )}
              </div>

              {showAudio && sub.audio_url && (
                <audio className="mt-2 w-full h-8" controls src={sub.audio_url} />
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
