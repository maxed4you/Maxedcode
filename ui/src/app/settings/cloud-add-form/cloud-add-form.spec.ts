import { ComponentFixture, TestBed } from '@angular/core/testing';
import { CloudAddForm } from './cloud-add-form';

describe('CloudAddForm', () => {
  let component: CloudAddForm;
  let fixture: ComponentFixture<CloudAddForm>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [CloudAddForm],
    }).compileComponents();

    fixture = TestBed.createComponent(CloudAddForm);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
