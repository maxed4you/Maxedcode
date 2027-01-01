import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ApprovalCard } from './approval-card';

describe('ApprovalCard', () => {
  let component: ApprovalCard;
  let fixture: ComponentFixture<ApprovalCard>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ApprovalCard],
    }).compileComponents();

    fixture = TestBed.createComponent(ApprovalCard);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('request', { id: 'p1', tool: 'powershell', input: { command: 'dir' }, decision: null });
    await fixture.whenStable();
  });

  it('shows a step on the screen by the name of what it presses', async () => {
    const input = { do: 'click', ref: 12, irreversible: true, told: '→ click button Send @ telegram.exe', mark: 'Send' };
    fixture.componentRef.setInput('request', { id: 'p2', tool: 'computer', input, decision: null });
    await fixture.whenStable();
    const page = fixture.nativeElement as HTMLElement;
    expect(page.querySelector('.ap-body')?.textContent).toBe('→ click button Send @ telegram.exe');
    expect(page.textContent).toContain('apIrreversible');
    expect(page.querySelectorAll('button').length).toBe(3);
    // a number on a page is another button tomorrow: no "always" there
    fixture.componentRef.setInput('request', { id: 'p3', tool: 'browser', input: { action: 'click', ref: 12, told: '→ click button "Pay"', mark: 'Pay' }, decision: null });
    await fixture.whenStable();
    expect(page.querySelectorAll('button').length).toBe(2);
    expect(page.textContent).toContain('apIrreversible');
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
