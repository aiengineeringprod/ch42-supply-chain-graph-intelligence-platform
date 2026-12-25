import '@testing-library/jest-dom/vitest';

// jsdom does not implement ResizeObserver, which Recharts' ResponsiveContainer needs.
if (typeof globalThis.ResizeObserver === 'undefined') {
  class ResizeObserverStub {
    observe(): void {}
    unobserve(): void {}
    disconnect(): void {}
  }
  globalThis.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver;
}
