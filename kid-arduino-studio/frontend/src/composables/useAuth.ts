import { ref, computed } from 'vue';
import type { AuthUser, UserRole } from '../types/auth';
import { api, onUnauthorizedResponse } from '../api/client';

const currentUser = ref<AuthUser | null>(null);
const authReady = ref(false);
let listenerBound = false;

/**
 * Legacy tarayıcı depolamasındaki güvensiz anahtarları ve isAdmin bayrağını temizler.
 */
function purgeLegacyInsecureStorage() {
  try {
    const keysToRemove = [
      'kid_arduino_is_admin',
      'kid_arduino_gemini_key',
      'kid_arduino_openai_key',
      'kid_arduino_anthropic_key',
      'kid_arduino_api_key',
      'kid_arduino_selected_model',
      'kid_arduino_saved_projects',
    ];
    for (const k of keysToRemove) {
      localStorage.removeItem(k);
    }
  } catch {
    // ignore
  }
}

export function defaultRouteForRole(role?: UserRole | null): string {
  switch (role) {
    case 'super_admin':
      return '/sistem-yonetimi';
    case 'school_admin':
    case 'school_staff':
      return '/mudur';
    case 'teacher':
      return '/ogretmen';
    case 'parent':
      return '/veli';
    case 'student':
      return '/studyo';
    default:
      return '/giris';
  }
}

export function useAuth() {
  if (!listenerBound) {
    listenerBound = true;
    onUnauthorizedResponse(() => {
      currentUser.value = null;
    });
  }

  const isAuthenticated = computed(() => Boolean(currentUser.value));

  async function refreshSession(): Promise<AuthUser | null> {
    purgeLegacyInsecureStorage();
    try {
      const res = await api.getMe();
      currentUser.value = res.user;
      return res.user;
    } catch {
      currentUser.value = null;
      return null;
    } finally {
      authReady.value = true;
    }
  }

  function setAuthenticatedUser(user: AuthUser) {
    purgeLegacyInsecureStorage();
    currentUser.value = user;
    authReady.value = true;
  }

  async function logoutSession() {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    currentUser.value = null;
  }

  return {
    currentUser,
    authReady,
    isAuthenticated,
    refreshSession,
    setAuthenticatedUser,
    logoutSession,
  };
}
