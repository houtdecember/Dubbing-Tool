export default function LogsPanel({ logs }) {
  if (!logs || logs.length === 0) return null;

  return (
    <details className="mt-4 group" open={false}>
      <summary className="cursor-pointer text-sm font-medium text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200">
        Processing logs ({logs.length})
      </summary>
      <div className="mt-2 max-h-48 overflow-y-auto bg-gray-900 text-gray-200 text-xs font-mono rounded-lg p-3 space-y-0.5">
        {logs.map((line, i) => (
          <div key={i}>{line}</div>
        ))}
      </div>
    </details>
  );
}
