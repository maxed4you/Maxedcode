import { FakeServerApi } from './fake-server-api';
import { ServerApi } from './server-api';

/** The provider line for TestBed. */
export function fakeServer(
  answers: Record<string, unknown> = {},
  streams: Record<string, unknown[] | Error> = {},
): { provide: typeof ServerApi; useValue: FakeServerApi } {
  return { provide: ServerApi, useValue: new FakeServerApi(answers, streams) };
}
