// Run before every test file (angular.json -> test -> setupFiles): what the page uses and the test's DOM lacks.

// The files of one worker share its DOM: what the one before kept (a draft in the window's memory, timers or globals it
// replaced) must not reach this one. With few workers, as on GitHub, tests failed by their order.
localStorage.clear();
vi.useRealTimers();
vi.unstubAllGlobals();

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
