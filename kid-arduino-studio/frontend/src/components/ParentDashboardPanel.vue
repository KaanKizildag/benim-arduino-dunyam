<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { api } from '../api/client';
import type { AuthUser, MediaItem, NotificationItem } from '../types/auth';
import type { SavedProjectEntry } from '../types/project';

defineProps<{
  user: AuthUser | null;
}>();

defineEmits<{
  (e: 'logout'): void;
}>();

const consentTemplate = ref<{ version: string; text: string }>({ version: 'kvkk-v1.0', text: '' });
const children = ref<any[]>([]);
const projects = ref<SavedProjectEntry[]>([]);
const mediaByProject = ref<Record<string, MediaItem[]>>({});
const notifications = ref<NotificationItem[]>([]);
const unreadCount = ref(0);
const statusBanner = ref('');
const errorBanner = ref('');

async function loadParentData() {
  errorBanner.value = '';
  try {
    const [childData, projList, notifData] = await Promise.all([
      api.getParentChildren(),
      api.getSavedProjects(),
      api.getNotifications(),
    ]);
    consentTemplate.value = childData.consent_template;
    children.value = childData.children;
    projects.value = projList;
    notifications.value = notifData.items;
    unreadCount.value = notifData.unread_count;

    for (const p of projList) {
      try {
        mediaByProject.value[p.id] = await api.getProjectMedia(p.id);
      } catch {
        mediaByProject.value[p.id] = [];
      }
    }
  } catch (err: any) {
    errorBanner.value = err?.message || 'Veli bilgileri alınamadı.';
  }
}

async function handleGrantConsent(studentId: string) {
  try {
    await api.grantConsent(studentId, consentTemplate.value.version, consentTemplate.value.text);
    statusBanner.value = 'KVKK medya açık rızası onaylandı ve kaydedildi.';
    await loadParentData();
  } catch (err: any) {
    errorBanner.value = err?.message || 'Rıza kaydedilemedi.';
  }
}

async function handleRevokeConsent(studentId: string) {
  try {
    await api.revokeConsent(studentId);
    statusBanner.value = 'Medya açık rızası geri çekildi; mevcut medyalara erişim anında kapatıldı.';
    await loadParentData();
  } catch (err: any) {
    errorBanner.value = err?.message || 'Rıza geri çekilemedi.';
  }
}

async function handleReadAllNotifications() {
  try {
    await api.markAllNotificationsRead();
    await loadParentData();
  } catch {
    // ignore
  }
}

onMounted(() => {
  void loadParentData();
});
</script>

<template>
  <div class="min-h-screen doodle-bg flex flex-col select-none">
    <header class="bg-[#7dd3fc] px-4 sm:px-6 py-3 border-b-[3px] border-slate-900 flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <div class="w-11 h-11 rounded-2xl bg-[#fef08a] border-2 border-slate-900 shadow-[0_3px_0_#0f172a] flex items-center justify-center text-2xl">
          👪
        </div>
        <div>
          <h1 class="text-lg sm:text-xl font-black text-slate-900">Veli Bilgilendirme & KVKK Paneli</h1>
          <p class="text-xs font-extrabold text-slate-700">
            {{ user?.institution_name }} • {{ user?.display_name }} (Salt Okunur Proje & Medya İzleme)
          </p>
        </div>
      </div>

      <div class="flex items-center gap-2">
        <div class="px-3 py-1.5 rounded-2xl bg-white border-2 border-slate-900 text-xs font-black flex items-center gap-1.5">
          <span>🔔 Bildirimler</span>
          <span v-if="unreadCount > 0" class="px-2 py-0.2 rounded-full bg-rose-500 text-white text-[10px]">
            {{ unreadCount }} Yeni
          </span>
        </div>
        <button
          type="button"
          @click="$emit('logout')"
          class="px-3.5 py-2 rounded-2xl bg-rose-500 hover:bg-rose-600 border-2 border-slate-900 shadow-[0_3px_0_#9f1239] font-black text-xs text-white cursor-pointer"
        >
          🚪 Çıkış
        </button>
      </div>
    </header>

    <main class="max-w-5xl w-full mx-auto p-4 sm:p-6 space-y-5 flex-1">
      <div v-if="statusBanner" class="p-3 rounded-2xl bg-emerald-100 border-2 border-slate-900 text-xs font-black text-emerald-950 flex justify-between">
        <span>✅ {{ statusBanner }}</span>
        <button type="button" @click="statusBanner = ''" class="cursor-pointer">✕</button>
      </div>
      <div v-if="errorBanner" class="p-3 rounded-2xl bg-rose-100 border-2 border-slate-900 text-xs font-black text-rose-950 flex justify-between">
        <span>⚠️ {{ errorBanner }}</span>
        <button type="button" @click="errorBanner = ''" class="cursor-pointer">✕</button>
      </div>

      <!-- 1. KVKK AÇIK RIZA YÖNETİMİ (İLK GİRİŞTE VE HER ZAMAN ERİŞİLEBİLİR) -->
      <section class="bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-3">
        <div class="flex items-center justify-between flex-wrap gap-2">
          <h2 class="text-base font-black text-slate-900">🛡️ KVKK Açık Rıza Beyanı ({{ consentTemplate.version }})</h2>
          <span class="text-[11px] font-bold text-slate-500">İstediğiniz an rızayı verebilir veya geri çekebilirsiniz</span>
        </div>

        <p class="p-3.5 rounded-2xl bg-amber-50 border-2 border-amber-300 text-xs font-bold text-slate-800 leading-relaxed">
          {{ consentTemplate.text }}
        </p>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div
            v-for="ch in children"
            :key="ch.student_id"
            class="p-4 rounded-2xl bg-slate-50 border-2 border-slate-900 flex flex-col justify-between gap-3"
          >
            <div class="flex items-center gap-3">
              <span class="text-3xl">{{ ch.avatar || '🧑‍🚀' }}</span>
              <div>
                <div class="font-black text-sm text-slate-900">{{ ch.display_name }}</div>
                <div class="text-[11px] font-bold" :class="ch.consent_active ? 'text-emerald-700' : 'text-amber-800'">
                  {{ ch.consent_active ? '✅ Medya Rızası Aktif' : '🔒 Medya Rızası Kapalı / Verilmedi' }}
                </div>
              </div>
            </div>

            <div class="flex gap-2">
              <button
                v-if="!ch.consent_active"
                type="button"
                @click="handleGrantConsent(ch.student_id)"
                class="flex-1 py-2 rounded-xl bg-[#4ade80] hover:bg-emerald-400 border-2 border-slate-900 shadow-[0_2px_0_#15803d] font-black text-xs cursor-pointer"
              >
                ✅ Açık Rıza Ver
              </button>
              <button
                v-else
                type="button"
                @click="handleRevokeConsent(ch.student_id)"
                class="flex-1 py-2 rounded-xl bg-rose-100 hover:bg-rose-200 border-2 border-slate-900 font-black text-xs text-rose-900 cursor-pointer"
              >
                🚫 Rızayı Geri Çek
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- 2. UYGULAMA İÇİ BİLDİRİMLER -->
      <section v-if="notifications.length > 0" class="bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-2.5">
        <div class="flex items-center justify-between">
          <h2 class="text-base font-black text-slate-900">🔔 Son Bildirimler</h2>
          <button
            v-if="unreadCount > 0"
            type="button"
            @click="handleReadAllNotifications"
            class="px-3 py-1 rounded-xl bg-sky-100 border border-slate-900 text-xs font-black cursor-pointer"
          >
            Tümünü Okundu İşaretle
          </button>
        </div>
        <div
          v-for="n in notifications"
          :key="n.id"
          :class="[
            'p-3 rounded-2xl border-2 border-slate-900 text-xs',
            n.is_read ? 'bg-slate-50' : 'bg-[#fef08a]'
          ]"
        >
          <div class="font-black text-slate-900">{{ n.title }}</div>
          <div class="font-bold text-slate-700 mt-0.5">{{ n.message }}</div>
        </div>
      </section>

      <!-- 3. ÇOCUĞUN PAYLAŞILAN / ONAYLI PROJELERİ VE MEDYASI -->
      <section class="space-y-3">
        <h2 class="text-base font-black text-slate-900">🚀 Çocuğumun Paylaşılan & Onaylı Projeleri</h2>

        <div v-if="projects.length === 0" class="bg-white rounded-2xl p-6 border-2 border-slate-900 text-center text-xs font-bold text-slate-600">
          Henüz öğretmene gönderilmiş veya onaylanmış proje bulunmuyor.
        </div>

        <div
          v-for="p in projects"
          :key="p.id"
          class="bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-3"
        >
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 class="text-base font-black text-slate-900">{{ p.project.proje_adi }}</h3>
              <p class="text-xs font-bold text-slate-600">
                Öğrenci: <strong>{{ p.owner_student_name }}</strong> • {{ p.created_at }}
              </p>
            </div>
            <span class="px-3 py-1 rounded-full bg-[#4ade80] border-2 border-slate-900 text-xs font-black">
              {{ p.status === 'approved' ? '✅ Öğretmen Onaylı' : '📤 Paylaşıldı' }}
            </span>
          </div>

          <div v-if="p.teacher_note" class="p-3 rounded-2xl bg-emerald-50 border-2 border-emerald-400 text-xs font-bold text-emerald-950">
            👩‍🏫 <strong>Öğretmen Notu:</strong> {{ p.teacher_note }}
          </div>

          <!-- Medya Galerisi -->
          <div v-if="mediaByProject[p.id]?.length" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div v-for="m in mediaByProject[p.id]" :key="m.id" class="p-2.5 rounded-2xl bg-slate-50 border-2 border-slate-900 space-y-1">
              <img
                v-if="m.mime_type.startsWith('image/')"
                :src="m.stream_url"
                :alt="m.caption || 'Atölye fotoğrafı'"
                class="w-full h-48 object-cover rounded-xl border border-slate-900"
              />
              <video
                v-else
                :src="m.stream_url"
                controls
                class="w-full h-48 rounded-xl border border-slate-900 bg-black"
              ></video>
              <div v-if="m.caption" class="text-xs font-bold text-slate-700">{{ m.caption }}</div>
            </div>
          </div>
        </div>
      </section>
    </main>
  </div>
</template>
