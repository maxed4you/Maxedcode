/**
 * A stand-in for the maxedcode server in tests: GET answers come from `answers` (by path, or by the path without its
 * query); "POST <path>" answers likewise (default { ok: true }). Streams (a turn, a watch) come from `streams` by path
 * without its query: a list of lines, or an Error to fail with. Every POST and stream request is recorded in `posted`.
 *
 *   TestBed.configureTestingModule({ providers: [fakeServer({ '/api/sessions': [] })] })
 */
export class FakeServerApi {
  readonly posted: { path: string; body: unknown }[] = [];
  /** The paths asked for with GET, in order. */
  readonly got: string[] = [];

  constructor(
    private readonly answers: Record<string, unknown> = {},
    private readonly streams: Record<string, unknown[] | Error> = {},
  ) {}

  get<T>(path: string): Promise<T> {
    this.got.push(path);
    const answer = path in this.answers ? this.answers[path] : this.answers[path.split('?')[0]];
    if (answer === undefined) return Promise.reject(new Error(`no answer for GET ${path}`));
    if (answer instanceof Error) return Promise.reject(answer);
    return Promise.resolve(structuredClone(answer) as T);
  }

  post<T>(path: string, body: unknown): Promise<T> {
    this.posted.push({ path, body });
    const answer = this.answers['POST ' + path];
    if (answer instanceof Error) return Promise.reject(answer);
    return Promise.resolve(structuredClone(answer ?? { ok: true }) as T);
  }

  async readLines(path: string, body: unknown | null, onLine: (line: unknown) => void): Promise<void> {
    this.posted.push({ path, body });
    const stream = this.streams[path.split('?')[0]];
    if (stream instanceof Error) throw stream;
    for (const line of stream ?? []) onLine(structuredClone(line));
  }
}
