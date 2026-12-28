/**
 * Centralized API client & SSE stream handler with cookie-based auth,
 * synchronized X-CSRF-Token header, and automatic 401 session redirect.
 *
 * Security rule: API keys are NEVER stored in localStorage or sent via query/body
 * from student/teacher/parent/school_admin sessions.
 */

import type { SavedProjectEntry, AILogEntry, ProjeTasarimi } from '../types/project';
import type {
  AuthUser,
  ClassRosterResponse,
  MediaItem,
  NotificationItem,
  PairingCodeSummary,
  StudentParentsResponse,
} from '../types/auth';

export interface SSEEvent {
  type: string;
  [key: string]: any;
}

let inMemoryCsrfToken = '';
let unauthorizedCallbacks: Array<() => void> = [];

export function setClientCsrfToken(token: string) {
  inMemoryCsrfToken = token || '';
}

export function onUnauthorizedResponse(cb: () => void) {
  unauthorizedCallbacks.push(cb);
}

function readCookie(name: string): string {
  if (typeof document === 'undefined') return '';
  const match = document.cookie.match(new RegExp('(^|;\\s*)' + name + '=([^;]*)'));
  return match && match[2] ? decodeURIComponent(match[2]) : '';
}

export function getActiveCsrfToken(): string {
  return readCookie('kid_arduino_csrf') || inMemoryCsrfToken;
}

function buildHeaders(method: string, extra?: Record<string, string>, isFormData = false): Record<string, string> {
  const headers: Record<string, string> = { ...(extra || {}) };
  if (!isFormData && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  const upper = method.toUpperCase();
  if (upper !== 'GET' && upper !== 'HEAD' && upper !== 'OPTIONS') {
    const csrf = getActiveCsrfToken();
    if (csrf) {
      headers['X-CSRF-Token'] = csrf;
    }
  }
  return headers;
}

async function apiFetch<T = any>(
  url: string,
  options: {
    method?: string;
    body?: unknown;
    isFormData?: boolean;
    skipAuthRedirect?: boolean;
    signal?: AbortSignal;
  } = {}
): Promise<T> {
  const method = options.method || 'GET';
  const isFormData = Boolean(options.isFormData);
  const res = await fetch(url, {
    method,
    credentials: 'include',
    headers: buildHeaders(method, undefined, isFormData),
    signal: options.signal,
    body:
      options.body === undefined
        ? undefined
        : isFormData
          ? (options.body as BodyInit)
          : JSON.stringify(options.body),
  });

  if (res.status === 401 && !options.skipAuthRedirect) {
    unauthorizedCallbacks.forEach((cb) => {
      try {
        cb();
      } catch {
        // ignore
      }
    });
  }

  if (!res.ok) {
    let detail = `İstek başarısız oldu (HTTP ${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) detail = errBody.detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }

  return res.json() as Promise<T>;
}

/**
 * Robust SSE reader with credentials: 'include' and X-CSRF-Token protection.
 */
export async function streamSSE(
  url: string,
  body: unknown,
  onEvent: (event: SSEEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(url, {
    method: 'POST',
    credentials: 'include',
    headers: buildHeaders('POST'),
    signal,
    body: JSON.stringify(body),
  });

  if (res.status === 401) {
    unauthorizedCallbacks.forEach((cb) => cb());
  }

  if (!res.ok) {
    let detail = `Sunucudan yanıt alınamadı (HTTP ${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) detail = errBody.detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }

  if (!res.body) {
    throw new Error('Tarayıcı stream okuyucusunu desteklemiyor.');
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop() || '';

      for (const part of parts) {
        const lines = part.split('\n');
        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.slice(6));
              onEvent(data);
            } catch {
              // ignore partial chunk
            }
          }
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}

export const api = {
  // ---------------- Auth ----------------
  async loginAdult(identifier: string, password: string): Promise<{ csrf_token: string; user: AuthUser }> {
    const data = await apiFetch<{ csrf_token: string; user: AuthUser }>('/api/auth/login', {
      method: 'POST',
      body: { identifier, password },
      skipAuthRedirect: true,
    });
    setClientCsrfToken(data.csrf_token);
    return data;
  },

  async getClassRoster(joinCode: string): Promise<ClassRosterResponse> {
    const qs = encodeURIComponent(joinCode.trim().toUpperCase());
    return apiFetch<ClassRosterResponse>(`/api/auth/class-roster?join_code=${qs}`, {
      skipAuthRedirect: true,
    });
  },

  async loginStudent(payload: {
    join_code: string;
    student_id: string;
    pin: string;
  }): Promise<{ csrf_token: string; user: AuthUser }> {
    const data = await apiFetch<{ csrf_token: string; user: AuthUser }>('/api/auth/student-login', {
      method: 'POST',
      body: payload,
      skipAuthRedirect: true,
    });
    setClientCsrfToken(data.csrf_token);
    return data;
  },

  async loginIndividualStudent(payload: {
    username: string;
    pin: string;
  }): Promise<{ csrf_token: string; user: AuthUser }> {
    const data = await apiFetch<{ csrf_token: string; user: AuthUser }>('/api/auth/student-individual-login', {
      method: 'POST',
      body: payload,
      skipAuthRedirect: true,
    });
    setClientCsrfToken(data.csrf_token);
    return data;
  },

  async registerIndividualStudent(payload: {
    display_name: string;
    username: string;
    pin: string;
    avatar?: string;
  }): Promise<{ csrf_token: string; user: AuthUser }> {
    const data = await apiFetch<{ csrf_token: string; user: AuthUser }>('/api/auth/register-student', {
      method: 'POST',
      body: payload,
      skipAuthRedirect: true,
    });
    setClientCsrfToken(data.csrf_token);
    return data;
  },

  async registerIndividualParent(payload: {
    display_name: string;
    email: string;
    password: string;
    username?: string;
    avatar?: string;
  }): Promise<{ csrf_token: string; user: AuthUser }> {
    const data = await apiFetch<{ csrf_token: string; user: AuthUser }>('/api/auth/register-parent', {
      method: 'POST',
      body: payload,
      skipAuthRedirect: true,
    });
    setClientCsrfToken(data.csrf_token);
    return data;
  },

  async logout(): Promise<void> {
    await apiFetch('/api/auth/logout', { method: 'POST', skipAuthRedirect: true });
    setClientCsrfToken('');
  },

  async getMe(): Promise<{ csrf_token: string; user: AuthUser }> {
    const data = await apiFetch<{ csrf_token: string; user: AuthUser }>('/api/auth/me', {
      skipAuthRedirect: true,
    });
    setClientCsrfToken(data.csrf_token);
    return data;
  },

  // ---------------- Studio & Hardware ----------------
  async getModels() {
    return apiFetch('/api/models');
  },

  async getPorts() {
    const data = await apiFetch<{ ports: any[] }>('/api/ports');
    return data.ports || [];
  },

  async getStudentInventory(): Promise<string[]> {
    const data = await apiFetch<{ inventory: string[] }>('/api/student/my-inventory');
    return data.inventory || [];
  },

  async saveStudentInventory(inventory: string[]): Promise<string[]> {
    const data = await apiFetch<{ inventory: string[] }>('/api/student/my-inventory', {
      method: 'PUT',
      body: { inventory },
    });
    return data.inventory || [];
  },

  async generateStudentPairingCode(): Promise<PairingCodeSummary> {
    return apiFetch<PairingCodeSummary>('/api/student/pairing-code', { method: 'POST' });
  },

  async getStudentParents(): Promise<StudentParentsResponse> {
    return apiFetch<StudentParentsResponse>('/api/student/parents');
  },

  async getSavedProjects(): Promise<SavedProjectEntry[]> {
    return apiFetch<SavedProjectEntry[]>('/api/projects');
  },

  async saveProject(payload: {
    id?: string;
    prompt?: string;
    badge?: string;
    status?: string;
    project: ProjeTasarimi;
  }): Promise<SavedProjectEntry> {
    return apiFetch<SavedProjectEntry>('/api/projects', {
      method: 'POST',
      body: payload,
    });
  },

  async submitProject(projectId: string): Promise<SavedProjectEntry> {
    return apiFetch<SavedProjectEntry>(`/api/projects/${encodeURIComponent(projectId)}/submit`, {
      method: 'POST',
    });
  },

  async deleteProject(id: string): Promise<boolean> {
    await apiFetch(`/api/projects/${encodeURIComponent(id)}`, { method: 'DELETE' });
    return true;
  },

  async uploadCode(code: string, port?: string) {
    return apiFetch('/api/upload', {
      method: 'POST',
      body: { code, port },
    });
  },

  async fixCode(code: string, error: string, projectContext?: string): Promise<{ fixed_code: string }> {
    return apiFetch<{ fixed_code: string }>('/api/fix-code', {
      method: 'POST',
      body: {
        code,
        error,
        project_context: projectContext || '',
      },
    });
  },

  generateStream(
    payload: { prompt: string; inventory: string[] },
    onEvent: (event: SSEEvent) => void,
    signal?: AbortSignal
  ) {
    return streamSSE('/api/generate-stream', payload, onEvent, signal);
  },

  reviseStream(
    payload: { current_project: ProjeTasarimi; revision_prompt: string; inventory: string[] },
    onEvent: (event: SSEEvent) => void,
    signal?: AbortSignal
  ) {
    return streamSSE('/api/revise-stream', payload, onEvent, signal);
  },

  // ---------------- Teacher ----------------
  async getTeacherClasses(): Promise<any[]> {
    return apiFetch('/api/teacher/classes');
  },

  async getClassStudents(classId: string): Promise<any[]> {
    return apiFetch(`/api/teacher/classes/${encodeURIComponent(classId)}/students`);
  },

  async resetStudentPin(studentId: string, newPin?: string): Promise<{ student_id: string; display_name: string; new_pin: string }> {
    return apiFetch(`/api/teacher/students/${encodeURIComponent(studentId)}/reset-pin`, {
      method: 'POST',
      body: newPin ? { new_pin: newPin } : {},
    });
  },

  async regenerateClassCode(classId: string): Promise<{ class_id: string; join_code: string }> {
    return apiFetch(`/api/teacher/classes/${encodeURIComponent(classId)}/regenerate-code`, {
      method: 'POST',
    });
  },

  async getClassInventory(classId: string): Promise<{ class_id: string; items: Array<{ component_key: string; quantity: number }> }> {
    return apiFetch(`/api/classes/${encodeURIComponent(classId)}/inventory`);
  },

  async updateClassInventory(classId: string, items: Array<{ component_key: string; quantity: number }>) {
    return apiFetch(`/api/classes/${encodeURIComponent(classId)}/inventory`, {
      method: 'PUT',
      body: { items },
    });
  },

  async approveProject(projectId: string, teacherNote?: string): Promise<SavedProjectEntry> {
    return apiFetch(`/api/projects/${encodeURIComponent(projectId)}/approve`, {
      method: 'POST',
      body: { teacher_note: teacherNote || '' },
    });
  },

  async uploadProjectMedia(projectId: string, file: File, caption?: string): Promise<MediaItem> {
    const fd = new FormData();
    fd.append('file', file);
    if (caption) fd.append('caption', caption);
    return apiFetch<MediaItem>(`/api/projects/${encodeURIComponent(projectId)}/media`, {
      method: 'POST',
      body: fd,
      isFormData: true,
    });
  },

  async getProjectMedia(projectId: string): Promise<MediaItem[]> {
    return apiFetch<MediaItem[]>(`/api/projects/${encodeURIComponent(projectId)}/media`);
  },

  // ---------------- School Admin / Staff ----------------
  async getSchoolUsers(role?: string): Promise<any[]> {
    const qs = role ? `?role=${encodeURIComponent(role)}` : '';
    return apiFetch(`/api/school/users${qs}`);
  },

  async createSchoolUser(payload: {
    role: string;
    display_name: string;
    username?: string;
    email?: string;
    password?: string;
    pin?: string;
    avatar?: string;
  }) {
    return apiFetch('/api/school/users', { method: 'POST', body: payload });
  },

  async deleteSchoolUser(userId: string) {
    return apiFetch(`/api/school/users/${encodeURIComponent(userId)}`, { method: 'DELETE' });
  },

  async updateSchoolInstitution(name: string) {
    return apiFetch('/api/school/institution', { method: 'PATCH', body: { name } });
  },

  async getSchoolClasses(): Promise<any[]> {
    return apiFetch('/api/school/classes');
  },

  async createSchoolClass(name: string, gradeLevel?: string) {
    return apiFetch('/api/school/classes', {
      method: 'POST',
      body: { name, grade_level: gradeLevel || '' },
    });
  },

  async assignTeacherToClass(classId: string, teacherId: string) {
    return apiFetch(`/api/school/classes/${encodeURIComponent(classId)}/teachers`, {
      method: 'POST',
      body: { user_id: teacherId },
    });
  },

  async unassignTeacherFromClass(classId: string, teacherId: string) {
    return apiFetch(
      `/api/school/classes/${encodeURIComponent(classId)}/teachers/${encodeURIComponent(teacherId)}`,
      { method: 'DELETE' }
    );
  },

  async assignStudentToClass(classId: string, studentId: string) {
    return apiFetch(`/api/school/classes/${encodeURIComponent(classId)}/students`, {
      method: 'POST',
      body: { user_id: studentId },
    });
  },

  async unassignStudentFromClass(classId: string, studentId: string) {
    return apiFetch(
      `/api/school/classes/${encodeURIComponent(classId)}/students/${encodeURIComponent(studentId)}`,
      { method: 'DELETE' }
    );
  },

  async getParentLinks(): Promise<any[]> {
    return apiFetch('/api/school/parent-links');
  },

  async createParentLink(parentId: string, studentId: string, relationLabel = 'Veli') {
    return apiFetch('/api/school/parent-links', {
      method: 'POST',
      body: { parent_id: parentId, student_id: studentId, relation_label: relationLabel },
    });
  },

  async deleteParentLink(linkId: string) {
    return apiFetch(`/api/school/parent-links/${encodeURIComponent(linkId)}`, { method: 'DELETE' });
  },

  async getAuditLogs(): Promise<any[]> {
    return apiFetch('/api/audit-logs');
  },

  // ---------------- Parent & Notifications ----------------
  async getParentChildren(): Promise<{
    consent_template: { version: string; text: string };
    children: Array<{
      student_id: string;
      display_name: string;
      username?: string | null;
      avatar: string;
      account_type?: string;
      relation_label: string;
      consent_active: boolean;
      consent_version?: string | null;
      accepted_at?: string | null;
      revoked_at?: string | null;
    }>;
  }> {
    return apiFetch('/api/parent/children');
  },

  async createIndividualChild(payload: {
    display_name: string;
    username: string;
    pin: string;
    avatar?: string;
    relation_label?: string;
  }) {
    return apiFetch('/api/parent/children', { method: 'POST', body: payload });
  },

  async linkIndividualStudentByCode(pairingCode: string, relationLabel = 'Veli') {
    return apiFetch('/api/parent/link-student', {
      method: 'POST',
      body: { pairing_code: pairingCode, relation_label: relationLabel },
    });
  },

  async unlinkIndividualChild(studentId: string) {
    return apiFetch(`/api/parent/children/${encodeURIComponent(studentId)}/unlink`, {
      method: 'DELETE',
    });
  },

  async resetIndividualChildPin(
    studentId: string,
    newPin?: string
  ): Promise<{ student_id: string; display_name: string; username?: string | null; new_pin: string }> {
    return apiFetch(`/api/parent/children/${encodeURIComponent(studentId)}/reset-pin`, {
      method: 'POST',
      body: newPin ? { new_pin: newPin } : {},
    });
  },

  async sendParentProjectFeedback(projectId: string, parentNote: string): Promise<SavedProjectEntry> {
    return apiFetch<SavedProjectEntry>(`/api/parent/projects/${encodeURIComponent(projectId)}/feedback`, {
      method: 'POST',
      body: { parent_note: parentNote },
    });
  },

  async getIndividualChildInventory(studentId: string): Promise<string[]> {
    const data = await apiFetch<{ inventory: string[] }>(
      `/api/parent/children/${encodeURIComponent(studentId)}/inventory`
    );
    return data.inventory || [];
  },

  async updateIndividualChildInventory(studentId: string, inventory: string[]): Promise<string[]> {
    const data = await apiFetch<{ inventory: string[] }>(
      `/api/parent/children/${encodeURIComponent(studentId)}/inventory`,
      { method: 'PUT', body: { inventory } }
    );
    return data.inventory || [];
  },

  async grantConsent(studentId: string, version: string, text: string) {
    return apiFetch('/api/parent/consents', {
      method: 'POST',
      body: { student_id: studentId, consent_version: version, consent_text: text },
    });
  },

  async revokeConsent(studentId: string) {
    return apiFetch(`/api/parent/consents/${encodeURIComponent(studentId)}/revoke`, {
      method: 'POST',
    });
  },

  async getNotifications(): Promise<{ unread_count: number; items: NotificationItem[] }> {
    return apiFetch('/api/notifications');
  },

  async markNotificationRead(id: string) {
    return apiFetch(`/api/notifications/${encodeURIComponent(id)}/read`, { method: 'POST' });
  },

  async markAllNotificationsRead() {
    return apiFetch('/api/notifications/read-all', { method: 'POST' });
  },

  // ---------------- Super Admin ----------------
  async getInstitutions(): Promise<any[]> {
    return apiFetch('/api/super-admin/institutions');
  },

  async createInstitution(payload: {
    name: string;
    daily_message_limit: number;
    daily_project_limit: number;
    initial_admin_username?: string;
    initial_admin_password?: string;
    initial_admin_display_name?: string;
  }) {
    return apiFetch('/api/super-admin/institutions', { method: 'POST', body: payload });
  },

  async updateInstitution(instId: string, payload: Record<string, any>) {
    return apiFetch(`/api/super-admin/institutions/${encodeURIComponent(instId)}`, {
      method: 'PATCH',
      body: payload,
    });
  },

  async getSuperAdminStats() {
    return apiFetch('/api/super-admin/stats');
  },

  async getSuperAdminSettings(refresh = false) {
    const qs = refresh ? '?refresh=true' : '';
    return apiFetch(`/api/super-admin/settings${qs}`);
  },

  async fetchSuperAdminModels(providerKeys?: Record<string, string>) {
    return apiFetch<{
      models: Array<{ id: string; name: string; raw_name?: string; provider: string; category: string }>;
      by_provider: Record<string, Array<{ id: string; name: string; raw_name?: string; provider: string; category: string }>>;
      errors: Record<string, string | null>;
      configured_providers: string[];
    }>('/api/super-admin/fetch-models', {
      method: 'POST',
      body: { provider_keys: providerKeys || undefined },
    });
  },

  async updateSuperAdminSettings(payload: Record<string, any>) {
    return apiFetch('/api/super-admin/settings', { method: 'PUT', body: payload });
  },

  async getAILogs(): Promise<AILogEntry[]> {
    return apiFetch<AILogEntry[]>('/api/ai-logs');
  },

  async clearAILogs(): Promise<boolean> {
    await apiFetch('/api/ai-logs', { method: 'DELETE' });
    return true;
  },
};
