import { DIALOG_DATA, DialogRef } from '@angular/cdk/dialog';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ServiceModal } from './service-modal';

describe('ServiceModal', () => {
  let fixture: ComponentFixture<ServiceModal>;
  const closed: unknown[] = [];

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ServiceModal],
      providers: [
        { provide: DialogRef, useValue: { close: (result: unknown) => closed.push(result) } },
        { provide: DIALOG_DATA, useValue: { title: 'Rename', content: 'A new name', buttons: [{ name: 'Save', kind: 'main', action: () => 'saved' }] } },
      ],
    }).compileComponents();
    fixture = TestBed.createComponent(ServiceModal);
    await fixture.whenStable();
  });

  it('shows the title, the text and closes with the action of the button pressed', () => {
    expect(fixture.nativeElement.querySelector('h2').textContent).toBe('Rename');
    expect(fixture.nativeElement.querySelector('.text').textContent).toBe('A new name');
    (fixture.nativeElement.querySelector('.actions .btn') as HTMLButtonElement).click();
    expect(closed.at(-1)).toBe('saved');
  });
});
