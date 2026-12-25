export function ErrorBanner({ message, correlationId }: { message: string; correlationId?: string }) {
  return (
    <div className="banner banner-error" role="alert">
      <strong>Request failed.</strong> {message}
      {correlationId ? <span className="muted"> Correlation id: {correlationId}</span> : null}
    </div>
  );
}
