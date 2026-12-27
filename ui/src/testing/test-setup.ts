// Run before every test file (angular.json -> test -> setupFiles): what the page uses and the test's DOM lacks.

/** ResizeObserver (the chat follows its growing end with it) does nothing in tests: nothing is laid out there. */
if (!('ResizeObserver' in globalThis)) {
  class NoResizeObserver {
    observe(): void {
      // nothing to watch
    }
    unobserve(): void {
      // nothing to stop watching
    }
    disconnect(): void {
      // nothing to let go
    }
  }
  (globalThis as { ResizeObserver?: unknown }).ResizeObserver = NoResizeObserver;
}
