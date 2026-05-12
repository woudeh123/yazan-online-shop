import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { PresignedUpload } from './product.service';

export type TodoType = 'task' | 'reminder' | 'goal' | 'note';
export type TodoStatus = 'open' | 'done' | 'archived';
export type TodoPriority = 'low' | 'med' | 'high';

export interface TodoItem {
  userId: string;
  itemId: string;
  title: string;
  type: TodoType;
  status: TodoStatus;
  priority: TodoPriority;
  description?: string;
  dueDate?: string | null;
  tags: string[];
  images: string[];
  createdAt: string;
  updatedAt: string;
}

export type TodoCreate = Partial<
  Pick<TodoItem, 'description' | 'dueDate' | 'tags' | 'images' | 'priority' | 'status' | 'type'>
> & {
  title: string;
};

export type TodoPatch = Partial<
  Pick<
    TodoItem,
    | 'title'
    | 'description'
    | 'dueDate'
    | 'tags'
    | 'images'
    | 'priority'
    | 'status'
    | 'type'
  >
>;

@Injectable({ providedIn: 'root' })
export class TodoService {
  private readonly api = `${environment.apiUrl}/admin/todos`;

  constructor(private http: HttpClient) {}

  list(): Observable<{ items: TodoItem[] }> {
    return this.http.get<{ items: TodoItem[] }>(this.api);
  }

  create(item: TodoCreate): Observable<TodoItem> {
    return this.http.post<TodoItem>(this.api, item);
  }

  update(itemId: string, patch: TodoPatch): Observable<TodoItem> {
    return this.http.patch<TodoItem>(`${this.api}/${encodeURIComponent(itemId)}`, patch);
  }

  delete(itemId: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/${encodeURIComponent(itemId)}`);
  }

  getUploadUrl(filename: string, contentType: string): Observable<PresignedUpload> {
    return this.http.post<PresignedUpload>(`${this.api}/upload-url`, { filename, contentType });
  }

  /** Same multipart-POST pattern as ProductService.uploadToS3. */
  uploadToS3(presigned: PresignedUpload, file: File): Observable<void> {
    const form = new FormData();
    Object.entries(presigned.fields).forEach(([k, v]) => form.append(k, v));
    form.append('file', file, file.name);
    return this.http.post<void>(presigned.uploadUrl, form);
  }
}
