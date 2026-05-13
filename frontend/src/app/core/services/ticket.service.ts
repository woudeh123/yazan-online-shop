import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { PresignedUpload } from './product.service';

export type TicketStatus =
  | 'open'
  | 'in_progress'
  | 'waiting_customer'
  | 'resolved'
  | 'closed';
export type TicketPriority = 'low' | 'med' | 'high' | 'urgent';
export type TicketCategory =
  | 'general'
  | 'payment'
  | 'shipping'
  | 'refund'
  | 'product';
export type TicketType = 'customer_support' | 'internal';
export type MessageRole = 'customer' | 'admin' | 'system';

export interface TicketMessage {
  messageId: string;
  role: MessageRole;
  authorEmail: string;
  body: string;
  attachments?: string[];
  createdAt: string;
}

export interface TicketStatusEntry {
  status: TicketStatus;
  byRole: 'customer' | 'admin' | 'system';
  byEmail: string;
  note?: string;
  timestamp: string;
}

export interface Ticket {
  userId: string;
  ticketId: string;
  ticketType: TicketType;
  createdByRole: 'customer' | 'admin';
  subject: string;
  category: TicketCategory;
  status: TicketStatus;
  priority: TicketPriority;
  orderId?: string;
  customerEmail: string;
  messages: TicketMessage[];
  statusHistory: TicketStatusEntry[];
  createdAt: string;
  updatedAt: string;
  lastMessageAt: string;
  lastMessageBy: 'customer' | 'admin' | 'system';
}

export interface TicketCreate {
  subject: string;
  message: string;
  category?: TicketCategory;
  priority?: TicketPriority;
  orderId?: string;
  attachments?: string[];
}

export interface AdminTicketCreate extends TicketCreate {
  ticketType: TicketType;
  onBehalfOfUserId?: string;
  customerEmail?: string;
}

@Injectable({ providedIn: 'root' })
export class TicketService {
  private readonly api = environment.apiUrl;

  constructor(private http: HttpClient) {}

  // ── Customer ──────────────────────────────────────────────────────────
  myTickets(): Observable<{ items: Ticket[] }> {
    return this.http.get<{ items: Ticket[] }>(`${this.api}/tickets`);
  }
  myTicket(id: string): Observable<Ticket> {
    return this.http.get<Ticket>(`${this.api}/tickets/${encodeURIComponent(id)}`);
  }
  create(payload: TicketCreate): Observable<Ticket> {
    return this.http.post<Ticket>(`${this.api}/tickets`, payload);
  }
  reply(id: string, message: string, attachments: string[] = []): Observable<Ticket> {
    return this.http.post<Ticket>(
      `${this.api}/tickets/${encodeURIComponent(id)}/messages`,
      { message, attachments },
    );
  }
  customerSetStatus(id: string, status: 'closed' | 'open'): Observable<Ticket> {
    return this.http.patch<Ticket>(
      `${this.api}/tickets/${encodeURIComponent(id)}`,
      { status },
    );
  }
  customerUploadUrl(id: string, filename: string, contentType: string):
    Observable<PresignedUpload> {
    return this.http.post<PresignedUpload>(
      `${this.api}/tickets/${encodeURIComponent(id)}/messages/upload-url`,
      { filename, contentType },
    );
  }

  // ── Admin ─────────────────────────────────────────────────────────────
  adminList(filters: {
    status?: TicketStatus; priority?: TicketPriority; type?: TicketType;
  } = {}): Observable<{ items: Ticket[] }> {
    let params = new HttpParams();
    if (filters.status) params = params.set('status', filters.status);
    if (filters.priority) params = params.set('priority', filters.priority);
    if (filters.type) params = params.set('type', filters.type);
    return this.http.get<{ items: Ticket[] }>(`${this.api}/admin/tickets`, { params });
  }
  adminGet(id: string): Observable<Ticket> {
    return this.http.get<Ticket>(`${this.api}/admin/tickets/${encodeURIComponent(id)}`);
  }
  adminCreate(payload: AdminTicketCreate): Observable<Ticket> {
    return this.http.post<Ticket>(`${this.api}/admin/tickets`, payload);
  }
  adminReply(
    id: string, message: string, attachments: string[] = [], status?: TicketStatus,
  ): Observable<Ticket> {
    const body: Record<string, unknown> = { message, attachments };
    if (status) body['status'] = status;
    return this.http.post<Ticket>(
      `${this.api}/admin/tickets/${encodeURIComponent(id)}/messages`, body,
    );
  }
  adminUpdate(id: string, patch: {
    status?: TicketStatus; priority?: TicketPriority; note?: string;
  }): Observable<Ticket> {
    return this.http.patch<Ticket>(
      `${this.api}/admin/tickets/${encodeURIComponent(id)}`, patch,
    );
  }
  adminUploadUrl(id: string, filename: string, contentType: string):
    Observable<PresignedUpload> {
    return this.http.post<PresignedUpload>(
      `${this.api}/admin/tickets/${encodeURIComponent(id)}/messages/upload-url`,
      { filename, contentType },
    );
  }

  // ── Shared multipart-POST to S3 ───────────────────────────────────────
  uploadToS3(presigned: PresignedUpload, file: File): Observable<void> {
    const form = new FormData();
    Object.entries(presigned.fields).forEach(([k, v]) => form.append(k, v));
    form.append('file', file, file.name);
    return this.http.post<void>(presigned.uploadUrl, form);
  }
}
