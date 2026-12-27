import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ChangesView } from './changes-view';

describe('ChangesView', () => {
  let fixture: ComponentFixture<ChangesView>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [ChangesView] }).compileComponents();
    fixture = TestBed.createComponent(ChangesView);
    await fixture.whenStable();
  });

  it('says there are no changes in a new chat', () => {
    const page: HTMLElement = fixture.nativeElement;
    expect(page.querySelector('.empty')).toBeTruthy();
    expect((page.querySelector('.head button') as HTMLButtonElement).disabled).toBe(true);
  });
});
