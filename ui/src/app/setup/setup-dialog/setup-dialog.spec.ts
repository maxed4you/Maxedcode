import { ComponentFixture, TestBed } from '@angular/core/testing';
import { SetupDialog } from './setup-dialog';

describe('SetupDialog', () => {
  let component: SetupDialog;
  let fixture: ComponentFixture<SetupDialog>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SetupDialog],
    }).compileComponents();

    fixture = TestBed.createComponent(SetupDialog);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
