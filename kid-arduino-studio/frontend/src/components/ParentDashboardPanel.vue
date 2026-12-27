<script setup lang="ts">
import { ref, computed, onMounted } from 'vue';
import { api } from '../api/client';
import type { AuthUser, MediaItem, NotificationItem } from '../types/auth';
import type { SavedProjectEntry } from '../types/project';

const props = defineProps<{
  user: AuthUser | null;
}>();

defineEmits<{
  (e: 'logout'): void;
}>();

const isIndividualParent = computed(() => {
  return Boolean(props.user?.account_type === 'individual' && !props.user?.institution_id);
});

const KID_AVATARS = ['🧑‍🚀', '🤖', '🦊', '🐱', '🦄', '🦖', '🚀', '⚡', '🧠', '🦉'];

const consentTemplate = ref<{ version: string; text: string }>({ version: 'kvkk-v1.0', text: '' });
const children = ref<any[]>([]);
const projects = ref<SavedProjectEntry[]>([]);
const mediaByProject = ref<Record<string, MediaItem[]>>({});
const notifications = ref<NotificationItem[]>([]);
const unreadCount = ref(0);
const statusBanner = ref('');
const errorBanner = ref('');

// Bireysel Veli: Yeni Çocuk Profili Formu
const childDisplayName = ref('');
const childUsername = ref('');
const childPin = ref('');
const childAvatar = ref('🧑‍🚀');
const childRelation = ref('Veli');
const isCreatingChild = ref(false);

// Bireysel Veli: Eşleştirme Koduyla Bağlama Formu
const pairingCodeInput = ref('');
const pairingRelation = ref('Veli');
const isLinkingChild = ref(false);

// Bireysel Veli: PIN Sıfırlama Gösterimi
const latestResetPinInfo = ref<{ display_name: string; username?: string | null; new_pin: string } | null>(null);

// Bireysel Veli: Proje Tebrik Notu & Medya Yükleme
const feedbackDraftByProject = ref<Record<string, string>>({});
const savingFeedbackProjectId = ref<string | null>(null);
const uploadingMediaProjectId = ref<string | null>(null);

function hasConsentForStudent(studentId?: string | null): boolean {
  if (!studentId) return false;
  const ch = children.value.find((c) => c.student_id === studentId);
  return Boolean(ch?.consent_active);
}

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
      if (feedbackDraftByProject.value[p.id] === undefined) {
        feedbackDraftByProject.value[p.id] = p.parent_note || '';
      }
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

async function handleCreateChild() {
  errorBanner.value = '';
  statusBanner.value = '';
  if (!childDisplayName.value.trim() || !childUsername.value.trim() || !/^\d{4,6}$/.test(childPin.value.trim())) {
    errorBanner.value = 'Lütfen çocuk adı, kullanıcı adı ve 4-6 haneli sayısal PIN bilgilerini eksiksiz girin.';
    return;
  }
  isCreatingChild.value = true;
  try {
    const created = await api.createIndividualChild({
      display_name: childDisplayName.value.trim(),
      username: childUsername.value.trim(),
      pin: childPin.value.trim(),
      avatar: childAvatar.value,
      relation_label: childRelation.value.trim() || 'Veli',
    });
    statusBanner.value = `${created.display_name} profili oluşturuldu! Çocuğunuz 'Bireysel / Ev Girişi' ekranından '${created.username}' kullanıcı adı ve belirlediğiniz PIN ile giriş yapabilir.`;
    childDisplayName.value = '';
    childUsername.value = '';
    childPin.value = '';
    await loadParentData();
  } catch (err: any) {
    errorBanner.value = err?.message || 'Çocuk profili oluşturulamadı.';
  } finally {
    isCreatingChild.value = false;
  }
}

async function handleLinkByCode() {
  errorBanner.value = '';
  statusBanner.value = '';
  if (!pairingCodeInput.value.trim()) {
    errorBanner.value = 'Lütfen öğrencinizin paylaştığı 8 haneli eşleştirme kodunu girin.';
    return;
  }
  isLinkingChild.value = true;
  try {
    const res = await api.linkIndividualStudentByCode(pairingCodeInput.value.trim(), pairingRelation.value.trim() || 'Veli');
    statusBanner.value = `${res.display_name} (@${res.username}) hesabınıza başarıyla bağlandı! 🎉`;
    pairingCodeInput.value = '';
    await loadParentData();
  } catch (err: any) {
    errorBanner.value = err?.message || 'Eşleştirme kodu doğrulanamadı.';
  } finally {
    isLinkingChild.value = false;
  }
}

async function handleResetChildPin(studentId: string) {
  errorBanner.value = '';
  try {
    const res = await api.resetIndividualChildPin(studentId);
    latestResetPinInfo.value = {
      display_name: res.display_name,
      username: res.username,
      new_pin: res.new_pin,
    };
    statusBanner.value = `${res.display_name} için yeni PIN oluşturuldu ve eski oturumlar güvenle sonlandırıldı.`;
  } catch (err: any) {
    errorBanner.value = err?.message || 'PIN sıfırlanamadı.';
  }
}

async function handleUnlinkChild(studentId: string, displayName: string) {
  if (!window.confirm(`${displayName} ile olan veli bağlantısını kaldırmak istediğinize emin misiniz?`)) {
    return;
  }
  errorBanner.value = '';
  try {
    await api.unlinkIndividualChild(studentId);
    statusBanner.value = `${displayName} ile veli bağlantısı kaldırıldı.`;
    await loadParentData();
  } catch (err: any) {
    errorBanner.value = err?.message || 'Bağlantı kaldırılamadı.';
  }
}

async function handleSaveProjectFeedback(projectId: string) {
  const note = (feedbackDraftByProject.value[projectId] || '').trim();
  if (!note) {
    errorBanner.value = 'Lütfen çocuğunuz için kısa bir tebrik veya geri bildirim notu yazın.';
    return;
  }
  savingFeedbackProjectId.value = projectId;
  errorBanner.value = '';
  try {
    await api.sendParentProjectFeedback(projectId, note);
    statusBanner.value = 'Tebrik notunuz kaydedildi ve çocuğunuza bildirim gönderildi! 💌';
    await loadParentData();
  } catch (err: any) {
    errorBanner.value = err?.message || 'Not kaydedilemedi.';
  } finally {
    savingFeedbackProjectId.value = null;
  }
}

async function handleParentUploadMedia(projectId: string, ev: Event) {
  const input = ev.target as HTMLInputElement | null;
  const file = input?.files?.[0];
  if (!file) return;
  uploadingMediaProjectId.value = projectId;
  errorBanner.value = '';
  try {
    await api.uploadProjectMedia(projectId, file, 'Aile proje hatırası');
    statusBanner.value = 'Fotoğraf/video EXIF verileri temizlenerek projeye eklendi! 📸';
    await loadParentData();
  } catch (err: any) {
    errorBanner.value = err?.message || 'Medya yüklenemedi.';
  } finally {
    uploadingMediaProjectId.value = null;
    if (input) input.value = '';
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
          <h1 class="text-lg sm:text-xl font-black text-slate-900">
            {{ isIndividualParent ? 'Bireysel Aile & Veli Paneli' : 'Veli Bilgilendirme & KVKK Paneli' }}
          </h1>
          <p class="text-xs font-extrabold text-slate-700">
            {{ isIndividualParent ? '🏠 Bireysel Aile Hesabı' : user?.institution_name }} • {{ user?.display_name }}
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
      <div v-if="statusBanner" class="p-3 rounded-2xl bg-emerald-100 border-2 border-slate-900 text-xs font-black text-emerald-950 flex justify-between gap-2">
        <span>✅ {{ statusBanner }}</span>
        <button type="button" @click="statusBanner = ''" class="cursor-pointer shrink-0">✕</button>
      </div>
      <div v-if="errorBanner" class="p-3 rounded-2xl bg-rose-100 border-2 border-slate-900 text-xs font-black text-rose-950 flex justify-between gap-2">
        <span>⚠️ {{ errorBanner }}</span>
        <button type="button" @click="errorBanner = ''" class="cursor-pointer shrink-0">✕</button>
      </div>

      <!-- Yeni Üretilen PIN Bilgi Kutusu -->
      <div
        v-if="latestResetPinInfo"
        class="p-4 rounded-2xl bg-[#fef08a] border-[3px] border-slate-900 shadow-[0_4px_0_#ca8a04] flex flex-wrap items-center justify-between gap-3"
      >
        <div>
          <div class="text-xs font-black text-slate-800">🔑 {{ latestResetPinInfo.display_name }} İçin Yeni Giriş Bilgisi</div>
          <div class="text-sm font-black text-slate-950 mt-0.5 select-text">
            Kullanıcı Adı: <span class="font-mono">{{ latestResetPinInfo.username }}</span> • Yeni PIN:
            <span class="px-2 py-0.5 rounded-lg bg-white border-2 border-slate-900 font-mono text-base tracking-widest">{{ latestResetPinInfo.new_pin }}</span>
          </div>
        </div>
        <button
          type="button"
          @click="latestResetPinInfo = null"
          class="px-3 py-1.5 rounded-xl bg-white border-2 border-slate-900 text-xs font-black cursor-pointer"
        >
          Not Aldım, Kapat
        </button>
      </div>

      <!-- 0. BİREYSEL VELİ: ÇOCUK PROFİLİ OLUŞTURMA & EŞLEŞTİRME KODUYLA BAĞLAMA -->
      <section v-if="isIndividualParent" class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <!-- Yeni Çocuk Profili Aç -->
        <form
          @submit.prevent="handleCreateChild"
          class="bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-3"
        >
          <h2 class="text-base font-black text-slate-900">➕ Yeni Çocuk Profili Oluştur</h2>
          <p class="text-[11px] font-bold text-slate-600">
            Çocuğunuz için e-postasız, güvenli bir mucit hesabı açın. Çocuğunuz kullanıcı adı + PIN ile hemen stüdyoya girebilir.
          </p>

          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="av in KID_AVATARS"
              :key="av"
              type="button"
              @click="childAvatar = av"
              :class="[
                'w-9 h-9 rounded-xl border-2 border-slate-900 text-lg flex items-center justify-center cursor-pointer',
                childAvatar === av ? 'bg-[#fde047] shadow-[0_2px_0_#ca8a04]' : 'bg-slate-50'
              ]"
            >
              {{ av }}
            </button>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label class="block text-[11px] font-black mb-1">Çocuğun Adı</label>
              <input v-model="childDisplayName" required placeholder="Örn: Efe" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold bg-slate-50" />
            </div>
            <div>
              <label class="block text-[11px] font-black mb-1">Mucit Kullanıcı Adı</label>
              <input v-model="childUsername" required placeholder="Örn: efe_mucit" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold bg-slate-50" />
            </div>
          </div>

          <div class="grid grid-cols-2 gap-2.5">
            <div>
              <label class="block text-[11px] font-black mb-1">4–6 Haneli PIN</label>
              <input v-model="childPin" required maxlength="6" inputmode="numeric" placeholder="Örn: 2580" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-black tracking-widest bg-slate-50" />
            </div>
            <div>
              <label class="block text-[11px] font-black mb-1">Yakınlık</label>
              <input v-model="childRelation" placeholder="Anne / Baba / Veli" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold bg-slate-50" />
            </div>
          </div>

          <button
            type="submit"
            :disabled="isCreatingChild"
            class="w-full py-2.5 rounded-2xl bg-[#4ade80] hover:bg-emerald-400 border-2 border-slate-900 shadow-[0_3px_0_#15803d] active:translate-y-0.5 active:shadow-none font-black text-xs text-slate-950 cursor-pointer"
          >
            {{ isCreatingChild ? 'Oluşturuluyor...' : 'Çocuk Hesabı Aç ve Bağla 🚀' }}
          </button>
        </form>

        <!-- Mevcut Öğrenciyi Eşleştirme Koduyla Bağla -->
        <form
          @submit.prevent="handleLinkByCode"
          class="bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] flex flex-col justify-between gap-3"
        >
          <div class="space-y-3">
            <h2 class="text-base font-black text-slate-900">🔗 Mevcut Öğrenciyi Kodla Bağla</h2>
            <p class="text-[11px] font-bold text-slate-600 leading-relaxed">
              Çocuğunuz zaten kendi bireysel hesabını açtıysa, stüdyodaki <strong>"👪 Velim"</strong> ekranından ürettiği 8 haneli eşleştirme kodunu buraya yazın.
            </p>

            <div>
              <label class="block text-[11px] font-black mb-1">8 Haneli Eşleştirme Kodu</label>
              <input
                v-model="pairingCodeInput"
                maxlength="12"
                placeholder="Örn: K9M2-P4XR"
                class="w-full px-4 py-3 rounded-2xl border-2 border-slate-900 text-lg font-black uppercase tracking-widest text-center bg-[#fefce8] font-mono"
              />
            </div>

            <div>
              <label class="block text-[11px] font-black mb-1">Yakınlık Etiketi</label>
              <input v-model="pairingRelation" placeholder="Anne / Baba / Veli" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold bg-slate-50" />
            </div>
          </div>

          <button
            type="submit"
            :disabled="isLinkingChild"
            class="w-full py-2.5 rounded-2xl bg-[#fde047] hover:bg-[#facc15] border-2 border-slate-900 shadow-[0_3px_0_#ca8a04] active:translate-y-0.5 active:shadow-none font-black text-xs text-slate-950 cursor-pointer"
          >
            {{ isLinkingChild ? 'Doğrulanıyor...' : 'Eşleştirme Kodunu Onayla 🔗' }}
          </button>
        </form>
      </section>

      <!-- 1. KVKK AÇIK RIZA YÖNETİMİ & ÇOCUK KARTLARI -->
      <section class="bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-3">
        <div class="flex items-center justify-between flex-wrap gap-2">
          <h2 class="text-base font-black text-slate-900">🛡️ KVKK Açık Rıza Beyanı ({{ consentTemplate.version }})</h2>
          <span class="text-[11px] font-bold text-slate-500">İstediğiniz an rızayı verebilir veya geri çekebilirsiniz</span>
        </div>

        <p class="p-3.5 rounded-2xl bg-amber-50 border-2 border-amber-300 text-xs font-bold text-slate-800 leading-relaxed">
          {{ consentTemplate.text }}
        </p>

        <div v-if="children.length === 0" class="p-4 rounded-2xl bg-slate-50 border-2 border-dashed border-slate-300 text-center text-xs font-bold text-slate-600">
          Henüz hesabınıza bağlı öğrenci bulunmuyor. Yukarıdan yeni çocuk profili oluşturabilir veya eşleştirme koduyla bağlayabilirsiniz.
        </div>

        <div v-else class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div
            v-for="ch in children"
            :key="ch.student_id"
            class="p-4 rounded-2xl bg-slate-50 border-2 border-slate-900 flex flex-col justify-between gap-3"
          >
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-3 min-w-0">
                <span class="text-3xl shrink-0">{{ ch.avatar || '🧑‍🚀' }}</span>
                <div class="min-w-0">
                  <div class="font-black text-sm text-slate-900 truncate">{{ ch.display_name }}</div>
                  <div v-if="ch.username" class="text-[11px] font-mono font-bold text-sky-800 truncate">
                    @{{ ch.username }}
                  </div>
                  <div class="text-[11px] font-bold" :class="ch.consent_active ? 'text-emerald-700' : 'text-amber-800'">
                    {{ ch.consent_active ? '✅ Medya Rızası Aktif' : '🔒 Medya Rızası Kapalı / Verilmedi' }}
                  </div>
                </div>
              </div>
            </div>

            <div class="flex flex-wrap gap-2">
              <button
                v-if="!ch.consent_active"
                type="button"
                @click="handleGrantConsent(ch.student_id)"
                class="flex-1 py-2 px-3 rounded-xl bg-[#4ade80] hover:bg-emerald-400 border-2 border-slate-900 shadow-[0_2px_0_#15803d] font-black text-xs cursor-pointer"
              >
                ✅ Açık Rıza Ver
              </button>
              <button
                v-else
                type="button"
                @click="handleRevokeConsent(ch.student_id)"
                class="flex-1 py-2 px-3 rounded-xl bg-rose-100 hover:bg-rose-200 border-2 border-slate-900 font-black text-xs text-rose-900 cursor-pointer"
              >
                🚫 Rızayı Geri Çek
              </button>

              <button
                v-if="isIndividualParent"
                type="button"
                @click="handleResetChildPin(ch.student_id)"
                class="py-2 px-3 rounded-xl bg-[#fde047] hover:bg-[#facc15] border-2 border-slate-900 font-black text-xs cursor-pointer"
                title="Çocuğun PIN kodunu sıfırla"
              >
                🔑 PIN Sıfırla
              </button>
              <button
                v-if="isIndividualParent"
                type="button"
                @click="handleUnlinkChild(ch.student_id, ch.display_name)"
                class="py-2 px-2.5 rounded-xl bg-white hover:bg-rose-100 border-2 border-slate-900 font-black text-xs text-rose-800 cursor-pointer"
                title="Bağlantıyı kaldır"
              >
                ⛓️‍💥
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
        <h2 class="text-base font-black text-slate-900">
          {{ isIndividualParent ? '🚀 Çocuğumun Paylaştığı Projeler' : '🚀 Çocuğumun Paylaşılan & Onaylı Projeleri' }}
        </h2>

        <div v-if="projects.length === 0" class="bg-white rounded-2xl p-6 border-2 border-slate-900 text-center text-xs font-bold text-slate-600">
          {{
            isIndividualParent
              ? 'Henüz çocuğunuz tarafından sizinle paylaşılan bir proje yok. Çocuğunuz stüdyoda "Velimle Paylaş" butonuna bastığında projeler burada görünür!'
              : 'Henüz öğretmene gönderilmiş veya onaylanmış proje bulunmuyor.'
          }}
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

          <div v-if="p.parent_note" class="p-3 rounded-2xl bg-pink-50 border-2 border-pink-400 text-xs font-bold text-pink-950">
            💌 <strong>Veli Tebrik Notu:</strong> {{ p.parent_note }}
          </div>

          <!-- Bireysel Veli: Tebrik Notu Yazma & Medya Yükleme -->
          <div v-if="isIndividualParent" class="p-3.5 rounded-2xl bg-slate-50 border-2 border-slate-900 space-y-2.5">
            <div class="flex flex-col sm:flex-row gap-2">
              <input
                v-model="feedbackDraftByProject[p.id]"
                type="text"
                maxlength="600"
                placeholder="Çocuğunuza tebrik veya teşvik notu yazın (Örn: Harika olmuş! 🌟)"
                class="flex-1 px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold bg-white"
              />
              <button
                type="button"
                :disabled="savingFeedbackProjectId === p.id"
                @click="handleSaveProjectFeedback(p.id)"
                class="px-4 py-2 rounded-xl bg-pink-300 hover:bg-pink-400 border-2 border-slate-900 shadow-[0_2px_0_#0f172a] font-black text-xs cursor-pointer shrink-0"
              >
                {{ savingFeedbackProjectId === p.id ? 'Gönderiliyor...' : '💌 Tebrik Notu Gönder' }}
              </button>
            </div>

            <div class="flex items-center justify-between flex-wrap gap-2 pt-1">
              <label
                v-if="hasConsentForStudent(p.owner_student_id)"
                class="px-3.5 py-1.5 rounded-xl bg-[#fef08a] hover:bg-[#fde047] border-2 border-slate-900 shadow-[0_2px_0_#ca8a04] text-xs font-black cursor-pointer inline-flex items-center gap-1.5"
              >
                <span>📸</span>
                <span>{{ uploadingMediaProjectId === p.id ? 'Yükleniyor...' : 'Projeye Fotoğraf / Video Ekle' }}</span>
                <input
                  type="file"
                  accept="image/jpeg,image/png,video/mp4,video/webm"
                  class="hidden"
                  :disabled="uploadingMediaProjectId === p.id"
                  @change="handleParentUploadMedia(p.id, $event)"
                />
              </label>
              <span v-else class="text-[11px] font-bold text-amber-800">
                🔒 Fotoğraf/video eklemek için yukarıdan KVKK açık rızasını onaylayın.
              </span>
            </div>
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
