/** Waits until the promises started so far have run their next step (a fake server's answer has come). */
export function settled(): Promise<void> {
  return new Promise((done) => setTimeout(done, 0));
}
