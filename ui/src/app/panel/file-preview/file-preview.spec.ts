import { ComponentFixture, TestBed } from '@angular/core/testing';
import { settled } from '../../../testing/settled';
import { fakeServer } from '../../server/fake-server';
import { FilePreview } from './file-preview';

describe('FilePreview', () => {
  let fixture: ComponentFixture<FilePreview>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [FilePreview],
      providers: [
        fakeServer({
          '/api/texts': { lang: 'en', texts: {}, languages: [] },
          '/api/file': { path: 'C:\\work\\a.py', text: 'one\r\ntwo\nthree', mtime: 5 },
        }),
      ],
    }).compileComponents();
    fixture = TestBed.createComponent(FilePreview);
    fixture.componentRef.setInput('path', 'C:\\work\\a.py');
    await fixture.whenStable();
    await settled();
    await fixture.whenStable();
  });

  it('shows the text with its line numbers', () => {
    const page: HTMLElement = fixture.nativeElement;
    expect(page.querySelector('.numbers')?.textContent).toBe('1\n2\n3');
    expect(page.querySelector('.text')?.textContent).toBe('one\ntwo\nthree');
  });
});
