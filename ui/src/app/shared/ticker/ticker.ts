import { Service, signal } from '@angular/core';

const EVERY = 1000;

/** The time now (ms since 1970), once a second: running answers and steps show how long they have been at it. */
@Service()
export class Ticker {
  readonly now = signal(Date.now());

  constructor() {
    setInterval(() => this.now.set(Date.now()), EVERY);
  }
}
