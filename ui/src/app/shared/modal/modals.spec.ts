import { TestBed } from '@angular/core/testing';
import { fakeServer } from '../../server/fake-server';
import { Modals } from './modals';

describe('Modals', () => {
  let modals: Modals;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [fakeServer()] });
    modals = TestBed.inject(Modals);
  });

  it('a confirmation is true for its button, false when left', async () => {
    const yes = modals.confirm('Delete it?');
    expect(modals.current()?.request.choices.map((c) => c.id)).toEqual(['no', 'yes']);
    modals.answer('yes');
    expect(await yes).toBe(true);
    const left = modals.confirm('Delete it?');
    modals.answer(modals.current()!.request.cancel);
    expect(await left).toBe(false);
  });

  it('a prompt gives what was typed, or null', async () => {
    const name = modals.prompt('Rename', 'old');
    expect(modals.current()?.request.input).toBe('old');
    modals.answer('yes', 'new name');
    expect(await name).toBe('new name');
    const none = modals.prompt('Rename');
    modals.answer('no', 'typed');
    expect(await none).toBeNull();
  });

  it('a second question waits for the first', async () => {
    const first = modals.choose('One', '', [{ id: 'a', label: 'A' }]);
    const second = modals.choose('Two', '', [{ id: 'b', label: 'B' }]);
    expect(modals.current()?.request.title).toBe('One');
    modals.answer('a');
    expect(await first).toBe('a');
    expect(modals.current()?.request.title).toBe('Two');
    modals.answer('b');
    expect(await second).toBe('b');
    expect(modals.current()).toBeNull();
  });
});
