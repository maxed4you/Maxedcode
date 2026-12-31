import { TestBed } from '@angular/core/testing';
import { fakeServer } from '../../server/fake-server';
import { ChatSession } from './chat-session';
import { Seats } from './seats';

describe('Seats', () => {
  let seats: Seats;
  const newChat = () => {
    const session = new ChatSession('new:1', null, '', '');
    seats.giveDefaults(session);
    return session;
  };

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({ providers: [fakeServer()] });
    seats = TestBed.inject(Seats);
  });

  it('a new chat takes the level chosen last in a chat, until one is set in Settings', () => {
    seats.setEffort(newChat(), 'high');
    const open = newChat();
    expect(open.effort()).toBe('high');
    seats.followSettings(open);
    expect([open.effort(), newChat().effort()]).toEqual(['', '']);
  });

  it('a chat that has begun keeps its level', () => {
    const begun = new ChatSession('app-1', 'app-1', '', '');
    seats.setEffort(begun, 'low');
    seats.followSettings(begun);
    expect(begun.effort()).toBe('low');
  });
});
