interface FormFieldProps {
  label: string;
  error?: string;
  hint?: string;
  required?: boolean;
  children: React.ReactNode;
}

export function FormField({ label, error, hint, required, children }: FormFieldProps) {
  return (
    <div className="space-y-1.5">
      <label
        className="block text-sm font-medium"
        style={{ color: "var(--on-surface)" }}
      >
        {label}
        {required && (
          <span className="ml-1" style={{ color: "var(--tertiary)" }} aria-hidden="true">
            *
          </span>
        )}
      </label>
      {children}
      {hint && !error && (
        <p className="text-xs" style={{ color: "var(--on-surface-variant)" }}>
          {hint}
        </p>
      )}
      {error && (
        <p className="text-xs" style={{ color: "var(--tertiary)" }} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
