import { Component, OnInit } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import {
  TodoItem,
  TodoPriority,
  TodoService,
  TodoStatus,
  TodoType,
} from '../../core/services/todo.service';

type Tab = 'open' | 'done' | 'archived' | 'all';
type TypeFilter = TodoType | 'any';

@Component({
  selector: 'app-admin-todos',
  templateUrl: './admin-todos.component.html',
  styleUrls: ['./admin-todos.component.scss'],
})
export class AdminTodosComponent implements OnInit {
  items: TodoItem[] = [];
  loading = false;
  error = '';

  // Filters
  activeTab: Tab = 'open';
  typeFilter: TypeFilter = 'any';
  search = '';

  // Composer (new item)
  newItem = this.blankDraft();
  newImages: string[] = [];
  saving = false;
  uploading = false;
  composerOpen = false;

  // Inline edit (single field on a single item at a time)
  editingId: string | null = null;
  editDraft: Partial<TodoItem> = {};

  readonly types: TodoType[] = ['task', 'reminder', 'goal', 'note'];
  readonly priorities: TodoPriority[] = ['low', 'med', 'high'];

  constructor(private todos: TodoService) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.todos.list().subscribe({
      next: (resp) => {
        this.items = resp.items || [];
        this.loading = false;
      },
      error: () => {
        this.error = 'Liste konnte nicht geladen werden.';
        this.loading = false;
      },
    });
  }

  // ── Filtering ──────────────────────────────────────────────────────────
  get visible(): TodoItem[] {
    const q = this.search.trim().toLowerCase();
    return this.items
      .filter((i) => this.activeTab === 'all' || i.status === this.activeTab)
      .filter((i) => this.typeFilter === 'any' || i.type === this.typeFilter)
      .filter(
        (i) =>
          !q ||
          i.title.toLowerCase().includes(q) ||
          (i.description || '').toLowerCase().includes(q) ||
          i.tags.some((t) => t.includes(q)),
      )
      .sort((a, b) => {
        // Open items: by dueDate ascending (overdue first), then priority
        // then createdAt. Done/archived: newest first.
        if (this.activeTab !== 'open') return b.createdAt.localeCompare(a.createdAt);
        const ad = a.dueDate || '9999-12-31';
        const bd = b.dueDate || '9999-12-31';
        if (ad !== bd) return ad.localeCompare(bd);
        const pri = { high: 0, med: 1, low: 2 };
        if (pri[a.priority] !== pri[b.priority]) return pri[a.priority] - pri[b.priority];
        return b.createdAt.localeCompare(a.createdAt);
      });
  }

  counts(status: TodoStatus | 'all'): number {
    return status === 'all'
      ? this.items.length
      : this.items.filter((i) => i.status === status).length;
  }

  // ── Composer ───────────────────────────────────────────────────────────
  blankDraft(): {
    title: string;
    type: TodoType;
    priority: TodoPriority;
    description: string;
    dueDate: string;
    tags: string;
  } {
    return {
      title: '',
      type: 'task',
      priority: 'med',
      description: '',
      dueDate: '',
      tags: '',
    };
  }

  openComposer(): void {
    this.composerOpen = true;
    this.newItem = this.blankDraft();
    this.newImages = [];
  }

  cancelCompose(): void {
    this.composerOpen = false;
    this.newImages = [];
  }

  async addItem(): Promise<void> {
    const title = this.newItem.title.trim();
    if (!title || this.saving) return;
    this.saving = true;
    this.error = '';
    try {
      const created = await firstValueFrom(
        this.todos.create({
          title,
          type: this.newItem.type,
          priority: this.newItem.priority,
          description: this.newItem.description.trim() || undefined,
          dueDate: this.newItem.dueDate || undefined,
          tags: this.parseTags(this.newItem.tags),
          images: this.newImages,
        }),
      );
      this.items.unshift(created);
      this.cancelCompose();
    } catch {
      this.error = 'Konnte nicht gespeichert werden.';
    } finally {
      this.saving = false;
    }
  }

  // ── Image upload ───────────────────────────────────────────────────────
  /**
   * Browse → presigned POST → S3 → store the resulting public URL on the
   * draft. Same flow as the products composer.
   */
  async onFilePicked(event: Event, target: 'compose' | TodoItem): Promise<void> {
    const input = event.target as HTMLInputElement;
    const files = Array.from(input.files || []);
    if (!files.length) return;
    this.uploading = true;
    this.error = '';
    try {
      for (const file of files) {
        const presigned = await firstValueFrom(
          this.todos.getUploadUrl(file.name, file.type || 'image/jpeg'),
        );
        await firstValueFrom(this.todos.uploadToS3(presigned, file));
        if (target === 'compose') {
          this.newImages.push(presigned.imageUrl);
        } else {
          // Attach to an existing item — PATCH to persist.
          const next = [...(target.images || []), presigned.imageUrl];
          target.images = next;
          await firstValueFrom(this.todos.update(target.itemId, { images: next }));
        }
      }
    } catch {
      this.error = 'Bild-Upload fehlgeschlagen.';
    } finally {
      this.uploading = false;
      input.value = '';
    }
  }

  async removeImage(item: TodoItem | 'compose', url: string): Promise<void> {
    if (item === 'compose') {
      this.newImages = this.newImages.filter((u) => u !== url);
      return;
    }
    const next = item.images.filter((u) => u !== url);
    item.images = next;
    try {
      await firstValueFrom(this.todos.update(item.itemId, { images: next }));
    } catch {
      this.error = 'Bild konnte nicht entfernt werden.';
    }
  }

  // ── Inline update ──────────────────────────────────────────────────────
  startEdit(item: TodoItem): void {
    this.editingId = item.itemId;
    this.editDraft = {
      title: item.title,
      description: item.description,
      dueDate: item.dueDate,
      type: item.type,
      priority: item.priority,
      tags: [...item.tags],
    };
  }

  cancelEdit(): void {
    this.editingId = null;
    this.editDraft = {};
  }

  async saveEdit(item: TodoItem): Promise<void> {
    if (!this.editingId) return;
    try {
      const updated = await firstValueFrom(
        this.todos.update(item.itemId, {
          title: (this.editDraft.title || '').toString().trim(),
          description: (this.editDraft.description || '').toString(),
          dueDate: this.editDraft.dueDate || null,
          type: this.editDraft.type,
          priority: this.editDraft.priority,
          tags: this.editDraft.tags || [],
        }),
      );
      Object.assign(item, updated);
      this.cancelEdit();
    } catch {
      this.error = 'Speichern fehlgeschlagen.';
    }
  }

  async toggleDone(item: TodoItem): Promise<void> {
    const next: TodoStatus = item.status === 'done' ? 'open' : 'done';
    item.status = next;
    try {
      await firstValueFrom(this.todos.update(item.itemId, { status: next }));
    } catch {
      // Roll back the optimistic update.
      item.status = next === 'done' ? 'open' : 'done';
      this.error = 'Status konnte nicht geändert werden.';
    }
  }

  async archive(item: TodoItem): Promise<void> {
    const prev = item.status;
    item.status = 'archived';
    try {
      await firstValueFrom(this.todos.update(item.itemId, { status: 'archived' }));
    } catch {
      item.status = prev;
      this.error = 'Archivieren fehlgeschlagen.';
    }
  }

  async deleteItem(item: TodoItem): Promise<void> {
    if (!confirm(`"${item.title}" wirklich löschen?`)) return;
    try {
      await firstValueFrom(this.todos.delete(item.itemId));
      this.items = this.items.filter((i) => i.itemId !== item.itemId);
    } catch {
      this.error = 'Löschen fehlgeschlagen.';
    }
  }

  // ── Helpers ────────────────────────────────────────────────────────────
  parseTags(raw: string): string[] {
    return raw
      .split(',')
      .map((t) => t.trim().toLowerCase())
      .filter((t) => t.length > 0 && t.length <= 32)
      .slice(0, 10);
  }

  isOverdue(item: TodoItem): boolean {
    if (!item.dueDate || item.status !== 'open') return false;
    return item.dueDate < new Date().toISOString().slice(0, 10);
  }

  formatDate(s: string | null | undefined): string {
    if (!s) return '';
    return new Date(s).toLocaleDateString('de-DE');
  }
}
