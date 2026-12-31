import { TestBed } from '@angular/core/testing';
import { OpenChats } from '../session/open-chats';
import { Drafts } from './drafts';
import { ToChat } from './to-chat';

describe('ToChat', () => {
  let toChat: ToChat;
  const draft = () => TestBed.inject(Drafts).of(TestBed.inject(OpenChats).current())();

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({});
    toChat = TestBed.inject(ToChat);
  });

  it('attaches a file once, and mentions a folder after the typed text', () => {
    toChat.path('C:\\work\\a.py');
    toChat.path('C:\\work\\a.py');
    toChat.text('look at');
    toChat.path('C:\\my work', true);
    expect(draft().files.map((file) => file.path)).toEqual(['C:\\work\\a.py']);
    expect(draft().text).toBe('look at @"C:\\my work" ');
  });

  it('quotes text with its source, and keeps the end of a long one', () => {
    toChat.quote('\nboom\r\n', 'Terminal 1');
    toChat.quote('   ');
    toChat.quote('a'.repeat(30_000) + 'the error');
    expect(draft().quotes[0]).toBe('Terminal 1\nboom');
    expect(draft().quotes.length).toBe(2);
    expect(draft().quotes[1].length).toBeLessThan(20_010);
    expect(draft().quotes[1].endsWith('the error')).toBe(true);
  });
});
