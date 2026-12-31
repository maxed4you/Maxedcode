import { ComponentFixture, TestBed } from '@angular/core/testing';
import { settled } from '../../../testing/settled';
import { Toasts } from '../toast/toasts';
import { PasteButton } from './paste-button';

describe('PasteButton', () => {
  let fixture: ComponentFixture<PasteButton>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PasteButton],
    }).compileComponents();

    fixture = TestBed.createComponent(PasteButton);
    await fixture.whenStable();
  });

  it('gives the text of the clipboard, or says there is none', async () => {
    const told: string[] = [];
    fixture.componentInstance.pasted.subscribe((text) => told.push(text));
    const readText = vi.fn().mockResolvedValueOnce(' sk-123 \n').mockRejectedValueOnce(new Error('denied'));
    vi.stubGlobal('navigator', { ...navigator, clipboard: { readText } });
    const button = fixture.nativeElement.querySelector('button') as HTMLButtonElement;
    button.click();
    await settled();
    button.click();
    await settled();
    vi.unstubAllGlobals();
    expect(told).toEqual(['sk-123']);
    expect(TestBed.inject(Toasts).message()).toBeTruthy();
  });
});
