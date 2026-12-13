import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router';
import { h } from 'vue';
import { useAuth, defaultRouteForRole } from './composables/useAuth';

const EmptyRouteSlot = { render: () => h('div') };

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/giris' },
  { path: '/giris', name: 'login', component: EmptyRouteSlot },
  { path: '/studyo', name: 'studio', component: EmptyRouteSlot, meta: { roles: ['student', 'teacher', 'school_admin', 'school_staff'] } },
  { path: '/ogretmen', name: 'teacher', component: EmptyRouteSlot, meta: { roles: ['teacher'] } },
  { path: '/mudur', name: 'school_admin', component: EmptyRouteSlot, meta: { roles: ['school_admin', 'school_staff'] } },
  { path: '/veli', name: 'parent', component: EmptyRouteSlot, meta: { roles: ['parent'] } },
  { path: '/sistem-yonetimi', name: 'super_admin', component: EmptyRouteSlot, meta: { roles: ['super_admin'] } },
  { path: '/:pathMatch(.*)*', redirect: '/giris' },
];

export const router = createRouter({
  history: createWebHistory(),
  routes,
});

/**
 * UX amaçlı yönlendirme koruması (Gerçek yetkilendirme ve kurum izolasyonu
 * her zaman backend tarafında zorunlu olarak uygulanır).
 */
router.beforeEach(async (to) => {
  const { currentUser, authReady, refreshSession } = useAuth();
  if (!authReady.value) {
    await refreshSession();
  }

  const user = currentUser.value;
  if (to.name === 'login') {
    if (user) {
      return defaultRouteForRole(user.role);
    }
    return true;
  }

  if (!user) {
    return '/giris';
  }

  const allowedRoles = (to.meta.roles as string[] | undefined) || [];
  if (allowedRoles.length > 0 && !allowedRoles.includes(user.role)) {
    return defaultRouteForRole(user.role);
  }
  return true;
});
