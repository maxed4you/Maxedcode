import { ServerApi } from './server-api';

/**
 * A stand-in for the maxedcode server in tests: GET answers come from `answers` (by path, or by the path without
 * its query), every POST is recorded in `posted`.
 *
 *   TestBed.configureTestingModule({ providers: [{ provide: ServerApi, useValue: new FakeServerApi({...}) }] })
 */
export class FakeServerApi {
  readonly posted: { path: string; body: unknown }[] = [];

  constructor(private readonly answers: Record<string, unknown> = {}) {}

  get<T>(path: string): Promise<T> {
    const answer = path in this.answers ? this.answers[path] : this.answers[path.split('?')[0]];
    if (answer === undefined) return Promise.reject(new Error(`no answer for GET ${path}`));
    return Promise.resolve(structuredClone(answer) as T);
  }

  post<T>(path: string, body: unknown): Promise<T> {
    this.posted.push({ path, body });
    return Promise.resolve((this.answers['POST ' + path] ?? { ok: true }) as T);
  }

  readLines(): Promise<void> {
    return Promise.resolve();
  }
}

/** The provider line for TestBed. */
export function fakeServer(answers: Record<string, unknown> = {}): { provide: typeof ServerApi; useValue: FakeServerApi } {
  return { provide: ServerApi, useValue: new FakeServerApi(answers) };
}
