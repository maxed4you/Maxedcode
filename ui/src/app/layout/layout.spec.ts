import { TestBed } from '@angular/core/testing';
import { Layout } from './layout';

/** A window whose width the test sets: matchMedia answers "(max-width: Npx)" for it. */
function fakeWindow(width: number) {
  const watched: { limit: number; tell: (event: { matches: boolean }) => void }[] = [];
  vi.stubGlobal('matchMedia', (query: string) => {
    const limit = Number(/(\d+)px/.exec(query)?.[1]);
    return {
      matches: width <= limit,
      addEventListener: (_: string, tell: (event: { matches: boolean }) => void) => watched.push({ limit, tell }),
    };
  });
  return {
    resize: (to: number) => watched.forEach(({ limit, tell }) => tell({ matches: to <= limit })),
  };
}

describe('Layout', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it('keeps the sidebar beside the chat in a wide window and remembers a fold', () => {
    fakeWindow(1300);
    const layout = TestBed.inject(Layout);
    expect(layout.rail()).toBe(false);
    layout.setRail(true);
    expect(layout.rail()).toBe(true);
    expect(layout.sideOver()).toBe(false);
  });

  it('folds the sidebar in a narrow window and opens it over the chat', () => {
    const window = fakeWindow(1300);
    const layout = TestBed.inject(Layout);
    window.resize(480);
    expect(layout.rail()).toBe(true);
    layout.setRail(false);
    expect(layout.sideOver()).toBe(true);
    layout.closeSideOver();
    expect(layout.rail()).toBe(true);
    window.resize(1300); // the user never folded it
    expect(layout.rail()).toBe(false);
  });

  it('gives the sidebar’s place to the side panel in a window of middle width', () => {
    fakeWindow(900);
    const layout = TestBed.inject(Layout);
    layout.setPanel(false);
    expect(layout.rail()).toBe(false);
    layout.setPanel(true);
    expect(layout.rail()).toBe(true);
  });
});
