export function StepCard({ title, subtitle, children, active = true }) {
  return (
    <section
      className={`rounded-xl border p-5 mb-5 transition-opacity ${
        active
          ? "border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 opacity-100"
          : "border-gray-100 dark:border-gray-900 bg-gray-50 dark:bg-gray-950 opacity-50 pointer-events-none"
      }`}
    >
      <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-50">{title}</h2>
      {subtitle && (
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5 mb-3">{subtitle}</p>
      )}
      <div className={subtitle ? "" : "mt-3"}>{children}</div>
    </section>
  );
}

export function DownloadLink({ href, children }) {
  if (!href) return null;
  return (
    <a
      href={href}
      download
      className="inline-flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-md bg-gray-100 dark:bg-gray-800 text-gray-700 dark:text-gray-200 hover:bg-gray-200 dark:hover:bg-gray-700"
    >
      ⬇ {children}
    </a>
  );
}

export function PrimaryButton({ children, ...props }) {
  return (
    <button
      {...props}
      className="inline-flex items-center gap-2 text-sm font-medium px-4 py-2 rounded-md bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed"
    >
      {children}
    </button>
  );
}
