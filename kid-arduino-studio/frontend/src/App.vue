<script setup lang="ts">
import { watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import AuthLoginPanel from './components/AuthLoginPanel.vue';
import StudioWorkspaceView from './components/StudioWorkspaceView.vue';
import TeacherDashboardPanel from './components/TeacherDashboardPanel.vue';
import SchoolAdminDashboardPanel from './components/SchoolAdminDashboardPanel.vue';
import ParentDashboardPanel from './components/ParentDashboardPanel.vue';
import SuperAdminDashboardPanel from './components/SuperAdminDashboardPanel.vue';
import { useAuth, defaultRouteForRole } from './composables/useAuth';
import type { AuthUser } from './types/auth';

const route = useRoute();
const router = useRouter();
const { currentUser, authReady, setAuthenticatedUser, logoutSession, refreshSession } = useAuth();

// Herhangi bir API çağrısı 401 döndüğünde otomatik olarak /giris sayfasına yönlendirir
watch(currentUser, (u) => {
  if (authReady.value && !u && route.name !== 'login') {
    void router.push('/giris');
  }
});

function onAuthenticated(user: AuthUser) {
  setAuthenticatedUser(user);
  void router.push(defaultRouteForRole(user.role));
}

async function handleLogout() {
  await logoutSession();
  await router.push('/giris');
}

function goBackToRolePanel() {
  if (!currentUser.value) {
    void router.push('/giris');
    return;
  }
  void router.push(defaultRouteForRole(currentUser.value.role));
}

function openStudioPreview() {
  void router.push('/studyo');
}
</script>

<template>
  <div v-if="!authReady" class="min-h-screen doodle-bg flex items-center justify-center p-4 select-none">
    <div class="bg-white rounded-3xl px-6 py-4 border-[3px] border-slate-900 shadow-[0_6px_0_#0f172a] font-black text-sm flex items-center gap-2">
      <span class="animate-spin text-xl">⚙️</span>
      <span>Atölye Güvenlik Oturumu Kontrol Ediliyor...</span>
    </div>
  </div>

  <AuthLoginPanel
    v-else-if="!currentUser || route.name === 'login'"
    @authenticated="onAuthenticated"
  />

  <SuperAdminDashboardPanel
    v-else-if="route.name === 'super_admin' && currentUser.role === 'super_admin'"
    :user="currentUser"
    @logout="handleLogout"
  />

  <SchoolAdminDashboardPanel
    v-else-if="route.name === 'school_admin' && (currentUser.role === 'school_admin' || currentUser.role === 'school_staff')"
    :user="currentUser"
    @open-studio="openStudioPreview"
    @refresh-user="refreshSession"
    @logout="handleLogout"
  />

  <TeacherDashboardPanel
    v-else-if="route.name === 'teacher' && currentUser.role === 'teacher'"
    :user="currentUser"
    @open-studio="openStudioPreview"
    @logout="handleLogout"
  />

  <ParentDashboardPanel
    v-else-if="route.name === 'parent' && currentUser.role === 'parent'"
    :user="currentUser"
    @logout="handleLogout"
  />

  <StudioWorkspaceView
    v-else
    :user="currentUser"
    @back-to-panel="goBackToRolePanel"
    @refresh-user="refreshSession"
    @logout="handleLogout"
  />
</template>
