import { ComponentFixture, TestBed } from '@angular/core/testing';
import { AttachmentCard } from './attachment-card';

describe('AttachmentCard', () => {
  let component: AttachmentCard;
  let fixture: ComponentFixture<AttachmentCard>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AttachmentCard],
    }).compileComponents();

    fixture = TestBed.createComponent(AttachmentCard);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('file', { path: 'C:\\work\\a.txt', name: 'a.txt', size: 12 });
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
