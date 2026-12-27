import { ComponentFixture, TestBed } from '@angular/core/testing';
import { BrowserView } from './browser-view';

describe('BrowserView', () => {
  let fixture: ComponentFixture<BrowserView>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [BrowserView] }).compileComponents();
    fixture = TestBed.createComponent(BrowserView);
    fixture.componentRef.setInput('tab', { id: 'browser:1', kind: 'browser', label: 'Browser', target: '' });
    await fixture.whenStable();
  });

  it('opens a typed address in a sandboxed frame', async () => {
    const page: HTMLElement = fixture.nativeElement;
    const field = page.querySelector('input') as HTMLInputElement;
    field.value = 'angular.dev';
    page.querySelector('form')!.dispatchEvent(new Event('submit'));
    await new Promise((done) => setTimeout(done));
    await fixture.whenStable();
    const frame = page.querySelector('iframe');
    expect(frame?.getAttribute('src')).toBe('https://angular.dev/');
    expect(frame?.getAttribute('sandbox')).toContain('allow-scripts');
  });

  it('says what is wrong with an address', async () => {
    const page: HTMLElement = fixture.nativeElement;
    (page.querySelector('input') as HTMLInputElement).value = 'ftp://files.example';
    page.querySelector('form')!.dispatchEvent(new Event('submit'));
    await fixture.whenStable();
    expect(page.querySelector('.fail')?.textContent).toBeTruthy();
  });
});
