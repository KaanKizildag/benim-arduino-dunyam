export type UserRole =
  | 'super_admin'
  | 'school_admin'
  | 'school_staff'
  | 'teacher'
  | 'student'
  | 'parent';

export type AccountType = 'institutional' | 'individual';

export interface QuotaSummary {
  date: string;
  used_messages: number;
  used_projects: number;
  limit_messages: number;
  limit_projects: number;
  remaining_messages: number;
  remaining_projects: number;
}

export interface UserClassSummary {
  id: string;
  name: string;
  join_code: string;
}

export interface AuthUser {
  id: string;
  role: UserRole;
  account_type?: AccountType;
  username?: string | null;
  email?: string | null;
  display_name: string;
  avatar: string;
  institution_id?: string | null;
  institution_name?: string | null;
  institution_status?: string | null;
  classes?: UserClassSummary[];
  quota?: QuotaSummary | null;
  linked_parents_count?: number;
  has_active_consent?: boolean;
}

export interface PairingCodeSummary {
  code: string;
  formatted_code: string;
  expires_at: string;
}

export interface LinkedParentSummary {
  parent_id: string;
  display_name: string;
  avatar: string;
  relation_label: string;
  consent_active: boolean;
  linked_at: string;
}

export interface StudentParentsResponse {
  parents: LinkedParentSummary[];
  has_active_consent: boolean;
  active_pairing_code: PairingCodeSummary | null;
}

export interface ClassRosterStudent {
  id: string;
  display_name: string;
  avatar: string;
}

export interface ClassRosterResponse {
  class_id: string;
  class_name: string;
  institution_name: string;
  students: ClassRosterStudent[];
}

export interface MediaItem {
  id: string;
  project_id: string;
  student_id: string;
  mime_type: string;
  size_bytes: number;
  caption?: string | null;
  stream_url: string;
  created_at: string;
}

export interface NotificationItem {
  id: string;
  title: string;
  message: string;
  notification_type: string;
  related_project_id?: string | null;
  related_media_id?: string | null;
  is_read: boolean;
  created_at: string;
}
