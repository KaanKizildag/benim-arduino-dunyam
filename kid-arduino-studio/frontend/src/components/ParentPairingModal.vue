<script setup lang="ts">
import { ref, watch } from 'vue';
import { api } from '../api/client';
import type { LinkedParentSummary, NotificationItem, PairingCodeSummary } from '../types/auth';

const props = defineProps<{
  isOpen: boolean;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'updated'): void;
}>();

const parents = ref<LinkedParentSummary[]>([]);
const activeCode = ref<PairingCodeSummary | null>(null);
const hasActiveConsent = ref(false);
const notifications = ref<NotificationItem[]>([]);
const unreadCount = ref(0);
const isLoading = ref(false);
const isGeneratingCode = ref(false);
const copiedBanner = ref(false);
const errorMsg = ref('');

async function loadData() {
  errorMsg.value = '';
  isLoading.value = true;
  try {
    const [parentInfo, notifInfo] = await Promise.all([
      api.getStudentParents(),
      api.getNotifications(),
    ]);
    parents.value = parentInfo.parents;
    hasActiveConsent.value = parentInfo.has_active_consent;
    activeCode.value = parentInfo.active_pairing_code;
    notifications.value = notifInfo.items;
    unreadCount.value = notifInfo.unread_count;
  } catch (err: any) {
    errorMsg.value = err?.message || 'Veli bilgileri alınamadı.';
  } finally {
    isLoading.value = false;
  }
}

async function handleGenerateCode() {
  errorMsg.value = '';
  isGeneratingCode.value = true;
  try {
    activeCode.value = await api.generateStudentPairingCode();
    copiedBanner.value = false;
  } catch (err: any) {
    errorMsg.value = err?.message || 'Eşleştirme kodu üretilemedi.';
  } finally {
    isGeneratingCode.value = false;
  }
}

async function copyCode() {
  if (!activeCode.value) return;
  try {
    await navigator.clipboard.writeText(activeCode.value.formatted_code);
    copiedBanner.value = true;
    setTimeout(() => {
      copiedBanner.value = false;
    }, 2500);
  } catch {
    // ignore
  }
}

async function handleMarkAllRead() {
  try {
    await api.markAllNotificationsRead();
    unreadCount.value = 0;
    notifications.value = notifications.value.map((n) => ({ ...n, is_read: true }));
    emit('updated');
  } catch {
    // ignore
  }
}

watch(
  () => props.isOpen,
  (open) => {
    if (open) {
      void loadData();
    }
  }
);
</script>

<template>
  <div
    v-if="isOpen"
    class="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 bg-slate-900/65 backdrop-blur-xs select-none"
    @click.self="$emit('close')"
  >
    <div class="bg-[#fefce8] border-[3px] border-slate-900 rounded-[32px] w-full max-w-2xl max-h-[88vh] shadow-[0_12px_0_#0f172a] flex flex-col overflow-hidden">
      <!-- Başlık -->
      <div class="bg-[#7dd3fc] px-5 sm:px-6 py-4 border-b-[3px] border-slate-900 flex items-center justify-between gap-3 shrink-0">
        <div class="flex items-center gap-3">
          <div class="w-11 h-11 rounded-2xl bg-[#fef08a] border-2 border-slate-900 shadow-[0_3px_0_#0f172a] flex items-center justify-center text-2xl">
            👪
          </div>
          <div>
            <h2 class="text-lg font-black text-slate-900 leading-tight">
              Velimle Paylaşım & Bildirimler
            </h2>
            <p class="text-xs font-bold text-slate-700">
              Velini tek kodla hesabına bağla, yaptığın projeleri ve devre fotoğraflarını paylaş!
            </p>
          </div>
        </div>

        <button
          type="button"
          @click="$emit('close')"
          class="w-9 h-9 rounded-2xl bg-[#f43f5e] hover:bg-[#e11d48] border-2 border-slate-900 shadow-[0_3px_0_#9f1239] active:translate-y-0.5 active:shadow-none text-white font-black text-sm flex items-center justify-center cursor-pointer transition"
        >
          ✕
        </button>
      </div>

      <!-- Kaydırılabilir Gövde -->
      <div class="flex-1 overflow-y-auto p-5 space-y-4">
        <div v-if="errorMsg" class="p-3 rounded-2xl bg-rose-100 border-2 border-slate-900 text-xs font-black text-rose-950">
          ⚠️ {{ errorMsg }}
        </div>

        <!-- 1. Veli Eşleştirme Kodu Kartı -->
        <section class="bg-white rounded-3xl p-4 sm:p-5 border-2 border-slate-900 shadow-[0_4px_0_#0f172a] space-y-3">
          <div class="flex items-center justify-between gap-2 flex-wrap">
            <h3 class="text-sm font-black text-slate-900">🔗 Veli Eşleştirme Kodu</h3>
            <span class="px-2.5 py-0.5 rounded-full bg-sky-100 border border-slate-900 text-[10px] font-black text-sky-900">
              24 Saat Geçerli • Tek Kullanımlık
            </span>
          </div>
          <p class="text-xs font-bold text-slate-600 leading-relaxed">
            Annen veya baban kendi veli hesabından bu kodu girdiğinde seninle eşleşir; paylaştığın projeleri görebilir ve sana tebrik notu yazabilir!
          </p>

          <div
            v-if="activeCode"
            class="p-4 rounded-2xl bg-[#fef08a] border-2 border-slate-900 flex flex-wrap items-center justify-between gap-3"
          >
            <div>
              <div class="text-[10px] font-black uppercase text-slate-700">Aktif Eşleştirme Kodun</div>
              <div class="text-2xl sm:text-3xl font-black tracking-[0.2em] text-slate-950 select-text font-mono">
                {{ activeCode.formatted_code }}
              </div>
            </div>
            <button
              type="button"
              @click="copyCode"
              class="px-4 py-2 rounded-2xl bg-white hover:bg-emerald-100 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none text-xs font-black cursor-pointer"
            >
              {{ copiedBanner ? '✅ Kopyalandı!' : '📋 Kodu Kopyala' }}
            </button>
          </div>

          <button
            type="button"
            :disabled="isGeneratingCode"
            @click="handleGenerateCode"
            class="w-full py-2.5 px-4 rounded-2xl bg-[#4ade80] hover:bg-emerald-400 border-2 border-slate-900 shadow-[0_3px_0_#15803d] active:translate-y-0.5 active:shadow-none font-black text-xs text-slate-950 cursor-pointer transition"
          >
            {{ isGeneratingCode ? 'Kod Üretiliyor...' : activeCode ? '🔄 Yeni Eşleştirme Kodu Üret' : '✨ Veli Eşleştirme Kodu Üret' }}
          </button>
        </section>

        <!-- 2. Bağlı Velilerim -->
        <section class="bg-white rounded-3xl p-4 sm:p-5 border-2 border-slate-900 shadow-[0_4px_0_#0f172a] space-y-3">
          <div class="flex items-center justify-between">
            <h3 class="text-sm font-black text-slate-900">👨‍👩‍👧 Bağlı Velilerim ({{ parents.length }})</h3>
            <span
              :class="[
                'px-2.5 py-0.5 rounded-full border border-slate-900 text-[10px] font-black',
                hasActiveConsent ? 'bg-emerald-200 text-emerald-950' : 'bg-amber-100 text-amber-950'
              ]"
            >
              {{ hasActiveConsent ? '📸 Foto/Video Paylaşımı Açık' : '🔒 Foto/Video İçin Veli Rızası Bekleniyor' }}
            </span>
          </div>

          <div v-if="isLoading" class="text-xs font-bold text-slate-500">Yükleniyor...</div>
          <div
            v-else-if="parents.length === 0"
            class="p-3.5 rounded-2xl bg-slate-50 border-2 border-dashed border-slate-300 text-xs font-bold text-slate-600 text-center"
          >
            Henüz bağlı velin yok. Yukarıdan kod üretip velinle paylaşabilirsin! 🌟
          </div>
          <div v-else class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div
              v-for="p in parents"
              :key="p.parent_id"
              class="p-3 rounded-2xl bg-slate-50 border-2 border-slate-900 flex items-center gap-2.5"
            >
              <span class="text-2xl">{{ p.avatar || '👪' }}</span>
              <div class="min-w-0">
                <div class="text-xs font-black text-slate-900 truncate">{{ p.display_name }}</div>
                <div class="text-[11px] font-bold text-slate-600">{{ p.relation_label }}</div>
                <div class="text-[10px] font-black" :class="p.consent_active ? 'text-emerald-700' : 'text-amber-700'">
                  {{ p.consent_active ? '✅ KVKK Medya Rızası Aktif' : '⏳ Medya Rızası Onaylanmadı' }}
                </div>
              </div>
            </div>
          </div>
        </section>

        <!-- 3. Veliden Gelen Bildirimler & Tebrik Notları -->
        <section class="bg-white rounded-3xl p-4 sm:p-5 border-2 border-slate-900 shadow-[0_4px_0_#0f172a] space-y-2.5">
          <div class="flex items-center justify-between">
            <h3 class="text-sm font-black text-slate-900">🔔 Gelen Bildirimler ({{ unreadCount }} Yeni)</h3>
            <button
              v-if="unreadCount > 0"
              type="button"
              @click="handleMarkAllRead"
              class="px-3 py-1 rounded-xl bg-sky-100 hover:bg-sky-200 border border-slate-900 text-[11px] font-black cursor-pointer"
            >
              Tümünü Okundu İşaretle
            </button>
          </div>

          <div
            v-if="notifications.length === 0"
            class="p-3 rounded-2xl bg-slate-50 border border-slate-200 text-xs font-bold text-slate-500 text-center"
          >
            Henüz bildirimin yok. Projeni velinle paylaştığında tebrik notları burada görünecek! 🎉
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
      </div>
    </div>
  </div>
</template>
