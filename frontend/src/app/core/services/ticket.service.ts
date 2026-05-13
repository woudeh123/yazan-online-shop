import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';

export type TicketStatus =
  | 'open'
  | 'in_progress'
  | 'waiting_customer'
  | 'resolved'
  | 'closed';
export type TicketPriority = 'low' | 'med' | 'high';
export type TicketCategory =
  | 'general'
  | 'payment'
  | 'shipping'
  | 'refund'
  | 'product';
export type TicketRole = 'customer' | 'admin';

export interface TicketMessage {
  messageId: string;
  role: TicketRole;
  authorEmail: string;
  body: string;
  createdAt: string;
}

export interface TicketStatusEntry {
  status: TicketStatus;
  byRole: TicketRole | 'system';
  byEmail: string;
  note?: string;
  timestamp: string;
}

export interface Ticket {
  userId: string;
  ticketId: string;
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
  lastMessageBy: TicketRole;
}

export interface TicketCreate {
  subject: string;
  message: string;
  category?: TicketCategory;
  priority?: TicketPriority;
  orderId?: string;
}

@Injectable({ providedIn: 'root' })
export class TicketService {
  private readonly api = environment.apiUrl;

  constructor(private http: HttpClient) {}

  // ── Customer-facing ────────────────────────────────────────────────────
  myTickets(): Observable<{ items: Ticket[] }> {
    return this.http.get<{ items: Ticket[] }>(`${this.api}/tickets`);
  }

  myTicket(id: string): Observable<Ticket> {
    return this.http.get<Ticket>(`${this.api}/tickets/${encodeURIComponent(id)}`);
  }

  create(payload: TicketCreate): Observable<Ticket> {
    return this.http.post<Ticket>(`${this.api}/tickets`, payload);
  }

  reply(id: string, message: string): Observable<Ticket> {
    return this.http.post<Ticket>(
      `${this.api}/tickets/${encodeURIComponent(id)}/messages`,
      { message },
    );
  }

  // ── Admin-facing ───────────────────────────────────────────────────────
  /**
   * Admin list. `status` / `priority` are optional server-side filters; the
   * UI can also filter client-side because the result set is bounded.
   */
  adminList(filters: { status?: TicketStatus; priority?: TicketPriority } = {}):
    Observable<{ items: Ticket[] }> {
    let params = new HttpParams();
    if (filters.status) params = params.set('status', filters.status);
    if (filters.priority) params = params.set('priority', filters.priority);
    return this.http.get<{ items: Ticket[] }>(`${this.api}/admin/tickets`, { params });
  }

  adminGet(id: string): Observable<Ticket> {
    return this.http.get<Ticket>(`${this.api}/admin/tickets/${encodeURIComponent(id)}`);
  }

  adminReply(id: string, message: string, status?: TicketStatus): Observable<Ticket> {
    return this.http.post<Ticket>(
      `${this.api}/admin/tickets/${encodeURIComponent(id)}/messages`,
      status ? { message, status } : { message },
    );
  }

  adminUpdate(
    id: string,
    patch: { status?: TicketStatus; priority?: TicketPriority; note?: string },
  ): Observable<Ticket> {
    return this.http.patch<Ticket>(
      `${this.api}/admin/tickets/${encodeURIComponent(id)}`,
      patch,
    );
  }
}
