import { ComponentFixture, TestBed } from '@angular/core/testing';
import { LinkLine } from './link-line';

describe('LinkLine', () => {
  let fixture: ComponentFixture<LinkLine>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [LinkLine],
    }).compileComponents();

    fixture = TestBed.createComponent(LinkLine);
    fixture.componentRef.setInput('icon', 'globe');
    fixture.componentRef.setInput('name', 'Chrome');
    await fixture.whenStable();
  });

  it('names what maxedcode works with and draws the line whole once they are connected', async () => {
    expect(fixture.nativeElement.querySelector('.main').textContent).toBe('Chrome');
    expect(fixture.nativeElement.classList.contains('on')).toBe(false);
    fixture.componentRef.setInput('on', true);
    await fixture.whenStable();
    expect(fixture.nativeElement.classList.contains('on')).toBe(true);
  });
});
