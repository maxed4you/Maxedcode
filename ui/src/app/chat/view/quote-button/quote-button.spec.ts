import { ComponentFixture, TestBed } from '@angular/core/testing';
import { QuoteButton } from './quote-button';

describe('QuoteButton', () => {
  let fixture: ComponentFixture<QuoteButton>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [QuoteButton] }).compileComponents();
    fixture = TestBed.createComponent(QuoteButton);
    await fixture.whenStable();
  });

  it('shows nothing while no text of the chat is selected', async () => {
    document.dispatchEvent(new MouseEvent('mouseup'));
    await new Promise((done) => setTimeout(done));
    await fixture.whenStable();
    expect(fixture.nativeElement.querySelector('.quote-btn')).toBeNull();
  });
});
