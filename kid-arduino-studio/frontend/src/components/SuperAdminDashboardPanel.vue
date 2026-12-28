<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue';
import { api } from '../api/client';
import type { AuthUser } from '../types/auth';
import type { AILogEntry } from '../types/project';

defineProps<{
  user: AuthUser | null;
}>();

defineEmits<{
  (e: 'logout'): void;
}>();

type ProviderId = 'gemini' | 'openai' | 'anthropic';

interface AvailableModelItem {
  id: string;
  name: string;
  raw_name?: string;
  provider: string;
  category: string;
}

const PROVIDERS: Array<{ id: ProviderId; name: string; icon: string; placeholder: string }> = [
  { id: 'gemini', name: 'Google Gemini', icon: '✨', placeholder: 'AIza...' },
  { id: 'openai', name: 'OpenAI', icon: '🧠', placeholder: 'sk-...' },
  { id: 'anthropic', name: 'Anthropic Claude', icon: '🤖', placeholder: 'sk-ant-...' },
];

const activeTab = ref<'institutions' | 'settings' | 'stats' | 'logs'>('institutions');
const institutions = ref<any[]>([]);
const stats = ref<any>(null);
const settings = ref<any>(null);
const auditLogs = ref<any[]>([]);
const aiLogs = ref<AILogEntry[]>([]);

const msgBanner = ref('');
const errBanner = ref('');

// Yeni Kurum Formu
const instName = ref('');
const instMsgLimit = ref(500);
const instProjLimit = ref(200);
const initAdminUser = ref('');
const initAdminPass = ref('');

// AI Ayarları & Kotalar
const defaultModel = ref('');
const availableModels = ref<AvailableModelItem[]>([]);
const modelsByProvider = ref<Record<string, AvailableModelItem[]>>({
  gemini: [],
  openai: [],
  anthropic: [],
});
const providerErrors = ref<Record<string, string | null>>({
  gemini: null,
  openai: null,
  anthropic: null,
});

const keyInputs = ref<Record<ProviderId, string>>({
  gemini: '',
  openai: '',
  anthropic: '',
});
const clearedProviders = ref<Record<ProviderId, boolean>>({
  gemini: false,
  openai: false,
  anthropic: false,
});
const showKey = ref<Record<ProviderId, boolean>>({
  gemini: false,
  openai: false,
  anthropic: false,
});

const isFetchingModels = ref(false);
const isSavingSettings = ref(false);

const stuDailyMsg = ref(25);
const stuDailyProj = ref(10);
const instDailyMsg = ref(500);
const instDailyProj = ref(200);
const indDailyMsg = ref(20);
const indDailyProj = ref(8);

let fetchDebounceTimer: ReturnType<typeof setTimeout> | null = null;

const groupedModels = computed(() => {
  return PROVIDERS.map((p) => ({
    ...p,
    models: modelsByProvider.value[p.id] || [],
  })).filter((g) => g.models.length > 0);
});

const hasAnyUsableModel = computed(() => availableModels.value.length > 0);

function isProviderConfigured(provider: ProviderId): boolean {
  if (clearedProviders.value[provider]) return false;
  if (keyInputs.value[provider].trim()) return true;
  return Boolean(settings.value?.provider_keys_status?.[provider]?.configured);
}

function applyFetchedModels(data: {
  models: AvailableModelItem[];
  by_provider: Record<string, AvailableModelItem[]>;
  errors: Record<string, string | null>;
}) {
  availableModels.value = data.models || [];
  modelsByProvider.value = {
    gemini: data.by_provider?.gemini || [],
    openai: data.by_provider?.openai || [],
    anthropic: data.by_provider?.anthropic || [],
  };
  providerErrors.value = {
    gemini: data.errors?.gemini || null,
    openai: data.errors?.openai || null,
    anthropic: data.errors?.anthropic || null,
  };

  if (availableModels.value.length > 0) {
    const exists = availableModels.value.some((m: AvailableModelItem) => m.id === defaultModel.value);
    if (!exists) {
      defaultModel.value = availableModels.value[0]!.id;
    }
  } else {
    defaultModel.value = '';
  }
}

function buildPendingProviderKeysPayload(): Record<string, string> {
  const payload: Record<string, string> = {};
  for (const p of PROVIDERS) {
    const typed = keyInputs.value[p.id].trim();
    if (typed) {
      payload[p.id] = typed;
    } else if (clearedProviders.value[p.id]) {
      payload[p.id] = '';
    }
  }
  return payload;
}

async function fetchModelsForCurrentTokens() {
  isFetchingModels.value = true;
  errBanner.value = '';
  try {
    const overrides = buildPendingProviderKeysPayload();
    const res = await api.fetchSuperAdminModels(
      Object.keys(overrides).length > 0 ? overrides : undefined
    );
    applyFetchedModels(res);
  } catch (err: any) {
    errBanner.value = err?.message || 'Modeller getirilemedi.';
  } finally {
    isFetchingModels.value = false;
  }
}

function onTokenInput(provider: ProviderId) {
  if (keyInputs.value[provider].trim()) {
    clearedProviders.value[provider] = false;
  }
  if (fetchDebounceTimer) clearTimeout(fetchDebounceTimer);
  const val = keyInputs.value[provider].trim();
  if (val.length >= 12) {
    fetchDebounceTimer = setTimeout(() => {
      void fetchModelsForCurrentTokens();
    }, 650);
  }
}

async function handleClearProviderKey(provider: ProviderId) {
  keyInputs.value[provider] = '';
  clearedProviders.value[provider] = true;
  await fetchModelsForCurrentTokens();
}

async function loadAll() {
  errBanner.value = '';
  try {
    const [insts, st, cfg, al, ail] = await Promise.all([
      api.getInstitutions(),
      api.getSuperAdminStats(),
      api.getSuperAdminSettings(),
      api.getAuditLogs(),
      api.getAILogs(),
    ]);
    institutions.value = insts;
    stats.value = st;
    settings.value = cfg;
    auditLogs.value = al;
    aiLogs.value = ail;

    defaultModel.value = cfg.default_model || '';
    applyFetchedModels({
      models: cfg.available_models || [],
      by_provider: cfg.models_by_provider || {},
      errors: cfg.provider_errors || {},
    });

    stuDailyMsg.value = cfg.quotas?.student_daily_message_limit ?? 25;
    stuDailyProj.value = cfg.quotas?.student_daily_project_limit ?? 10;
    instDailyMsg.value = cfg.quotas?.institution_daily_message_limit ?? 500;
    instDailyProj.value = cfg.quotas?.institution_daily_project_limit ?? 200;
    indDailyMsg.value = cfg.quotas?.individual_daily_message_limit ?? 20;
    indDailyProj.value = cfg.quotas?.individual_daily_project_limit ?? 8;
  } catch (err: any) {
    errBanner.value = err?.message || 'Sistem yönetim verileri alınamadı.';
  }
}

async function handleCreateInstitution() {
  errBanner.value = '';
  try {
    await api.createInstitution({
      name: instName.value,
      daily_message_limit: instMsgLimit.value,
      daily_project_limit: instProjLimit.value,
      initial_admin_username: initAdminUser.value || undefined,
      initial_admin_password: initAdminPass.value || undefined,
    });
    instName.value = '';
    initAdminUser.value = '';
    initAdminPass.value = '';
    msgBanner.value = 'Yeni kurum başarıyla oluşturuldu!';
    await loadAll();
  } catch (err: any) {
    errBanner.value = err?.message || 'Kurum oluşturulamadı.';
  }
}

async function toggleInstitutionStatus(inst: any) {
  const nextStatus = inst.status === 'active' ? 'suspended' : 'active';
  try {
    await api.updateInstitution(inst.id, { status: nextStatus });
    msgBanner.value = `${inst.name} durumu '${nextStatus === 'active' ? 'Aktif' : 'Askıda'}' olarak güncellendi.`;
    await loadAll();
  } catch (err: any) {
    errBanner.value = err?.message || 'Durum değiştirilemedi.';
  }
}

async function handleSaveSettings() {
  errBanner.value = '';
  msgBanner.value = '';
  isSavingSettings.value = true;

  const providerKeys = buildPendingProviderKeysPayload();

  try {
    const updated = await api.updateSuperAdminSettings({
      default_model: defaultModel.value || '',
      quotas: {
        student_daily_message_limit: stuDailyMsg.value,
        student_daily_project_limit: stuDailyProj.value,
        institution_daily_message_limit: instDailyMsg.value,
        institution_daily_project_limit: instDailyProj.value,
        individual_daily_message_limit: indDailyMsg.value,
        individual_daily_project_limit: indDailyProj.value,
      },
      provider_keys: Object.keys(providerKeys).length > 0 ? providerKeys : undefined,
    });

    keyInputs.value = { gemini: '', openai: '', anthropic: '' };
    clearedProviders.value = { gemini: false, openai: false, anthropic: false };
    settings.value = updated;
    defaultModel.value = updated.default_model || '';
    applyFetchedModels({
      models: updated.available_models || [],
      by_provider: updated.models_by_provider || {},
      errors: updated.provider_errors || {},
    });

    msgBanner.value = 'AI ayarları ve kotalar başarıyla kaydedildi!';
  } catch (err: any) {
    errBanner.value = err?.message || 'Ayarlar kaydedilemedi.';
  } finally {
    isSavingSettings.value = false;
  }
}

async function handleClearAILogs() {
  await api.clearAILogs();
  aiLogs.value = [];
}

onMounted(() => {
  void loadAll();
});

onUnmounted(() => {
  if (fetchDebounceTimer) clearTimeout(fetchDebounceTimer);
});
</script>

<template>
  <div class="min-h-screen doodle-bg flex flex-col select-none">
    <header class="bg-[#7dd3fc] px-4 sm:px-6 py-3 border-b-[3px] border-slate-900 flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <div class="w-11 h-11 rounded-2xl bg-[#fef08a] border-2 border-slate-900 shadow-[0_3px_0_#0f172a] flex items-center justify-center text-2xl">
          🛡️
        </div>
        <div>
          <h1 class="text-lg sm:text-xl font-black text-slate-900">Sistem Yönetimi</h1>
          <p class="text-xs font-extrabold text-slate-700">
            Kurumlar, yapay zeka modelleri ve kullanım kotaları
          </p>
        </div>
      </div>

      <button
        type="button"
        @click="$emit('logout')"
        class="px-3.5 py-2 rounded-2xl bg-rose-500 hover:bg-rose-600 border-2 border-slate-900 shadow-[0_3px_0_#9f1239] font-black text-xs text-white cursor-pointer"
      >
        🚪 Çıkış
      </button>
    </header>

    <main class="max-w-6xl w-full mx-auto p-4 sm:p-6 space-y-4 flex-1">
      <div v-if="msgBanner" class="p-3 rounded-2xl bg-emerald-100 border-2 border-slate-900 text-xs font-black text-emerald-950 flex justify-between">
        <span>✅ {{ msgBanner }}</span>
        <button type="button" @click="msgBanner = ''" class="cursor-pointer">✕</button>
      </div>
      <div v-if="errBanner" class="p-3 rounded-2xl bg-rose-100 border-2 border-slate-900 text-xs font-black text-rose-950 flex justify-between">
        <span>⚠️ {{ errBanner }}</span>
        <button type="button" @click="errBanner = ''" class="cursor-pointer">✕</button>
      </div>

      <div class="flex flex-wrap gap-2">
        <button
          v-for="t in [
            { id: 'institutions', label: `🏛️ Kurumlar (${institutions.length})` },
            { id: 'settings', label: '🤖 AI Modeller & Kotalar' },
            { id: 'stats', label: '📊 İstatistikler' },
            { id: 'logs', label: '🛠️ Denetim & AI Logları' }
          ]"
          :key="t.id"
          type="button"
          @click="activeTab = t.id as any"
          :class="[
            'px-4 py-2 rounded-2xl border-2 border-slate-900 font-black text-xs sm:text-sm cursor-pointer',
            activeTab === t.id ? 'bg-[#fbbf24] shadow-[0_3px_0_#ca8a04]' : 'bg-white'
          ]"
        >
          {{ t.label }}
        </button>
      </div>

      <!-- SEKME 1: KURUMLAR -->
      <div v-if="activeTab === 'institutions'" class="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <form @submit.prevent="handleCreateInstitution" class="lg:col-span-5 bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-3">
          <h3 class="text-base font-black">➕ Yeni Kurum Oluştur</h3>
          <div>
            <label class="block text-[11px] font-black mb-1">Kurum Adı</label>
            <input v-model="instName" required placeholder="Örn: Cumhuriyet Bilim Merkezi" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
          </div>
          <div class="grid grid-cols-2 gap-2">
            <div>
              <label class="block text-[11px] font-black mb-1">Günlük Mesaj Üst Limiti</label>
              <input v-model.number="instMsgLimit" type="number" min="1" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
            </div>
            <div>
              <label class="block text-[11px] font-black mb-1">Günlük Proje Üst Limiti</label>
              <input v-model.number="instProjLimit" type="number" min="1" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
            </div>
          </div>
          <div class="pt-2 border-t border-slate-200 space-y-2">
            <div class="text-[11px] font-black text-slate-600">İlk Okul Müdürü Hesabı</div>
            <input v-model="initAdminUser" placeholder="Müdür kullanıcı adı" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
            <input v-model="initAdminPass" type="password" placeholder="Müdür parolası (en az 8 karakter)" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
          </div>
          <button type="submit" class="w-full py-2.5 rounded-2xl bg-[#4ade80] border-2 border-slate-900 shadow-[0_3px_0_#15803d] font-black text-xs cursor-pointer">
            Kurumu Aç 🚀
          </button>
        </form>

        <div class="lg:col-span-7 space-y-3">
          <div
            v-for="inst in institutions"
            :key="inst.id"
            class="bg-white rounded-2xl p-4 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] flex flex-wrap items-center justify-between gap-3"
          >
            <div>
              <div class="flex items-center gap-2">
                <span class="font-black text-sm">{{ inst.name }}</span>
                <span
                  :class="[
                    'px-2 py-0.5 rounded-full border border-slate-900 text-[10px] font-black uppercase',
                    inst.status === 'active' ? 'bg-emerald-200' : 'bg-rose-200'
                  ]"
                >
                  {{ inst.status === 'active' ? 'Aktif' : 'Askıda' }}
                </span>
              </div>
              <div class="text-xs font-bold text-slate-600 mt-1">
                Kullanıcı: {{ inst.user_count }} • Sınıf: {{ inst.class_count }} • Toplam Proje Sayısı: {{ inst.project_count }}
              </div>
              <div class="text-[11px] font-bold text-slate-500">
                Kurum Kotası: {{ inst.daily_project_limit }} proje/gün, {{ inst.daily_message_limit }} mesaj/gün
              </div>
            </div>

            <button
              type="button"
              @click="toggleInstitutionStatus(inst)"
              :class="[
                'px-3.5 py-2 rounded-xl border-2 border-slate-900 text-xs font-black cursor-pointer',
                inst.status === 'active' ? 'bg-rose-100 hover:bg-rose-200 text-rose-900' : 'bg-emerald-200 hover:bg-emerald-300'
              ]"
            >
              {{ inst.status === 'active' ? '⏸️ Askıya Al' : '▶️ Aktifleştir' }}
            </button>
          </div>
        </div>
      </div>

      <!-- SEKME 2: AI MODELLER, API ANAHTARLARI VE KOTA YÖNETİMİ -->
      <form v-else-if="activeTab === 'settings'" @submit.prevent="handleSaveSettings" class="space-y-4">
        <!-- 1. ADIM: API ANAHTARLARI -->
        <section class="bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-4">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 class="text-base font-black text-slate-900">🔑 Sağlayıcı API Anahtarları</h3>
              <p class="text-xs font-bold text-slate-600 mt-0.5">
                API anahtarını girdiğiniz sağlayıcıların kullanılabilir modelleri otomatik olarak aşağıda listelenir.
              </p>
            </div>
            <button
              type="button"
              :disabled="isFetchingModels"
              @click="fetchModelsForCurrentTokens"
              class="px-3.5 py-2 rounded-xl bg-[#fef08a] hover:bg-[#fde047] border-2 border-slate-900 shadow-[0_2px_0_#0f172a] active:translate-y-0.5 active:shadow-none font-black text-xs cursor-pointer disabled:opacity-50 flex items-center gap-1.5"
            >
              <span :class="{ 'animate-spin inline-block': isFetchingModels }">🔄</span>
              <span>{{ isFetchingModels ? 'Modeller Getiriliyor...' : 'Modelleri Getir' }}</span>
            </button>
          </div>

          <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div
              v-for="p in PROVIDERS"
              :key="p.id"
              class="p-3.5 rounded-2xl bg-slate-50 border-2 border-slate-900 flex flex-col justify-between gap-2.5"
            >
              <div class="space-y-2">
                <div class="flex items-center justify-between gap-2">
                  <span class="text-xs font-black text-slate-900">{{ p.icon }} {{ p.name }}</span>
                  <span
                    :class="[
                      'px-2 py-0.5 rounded-full border border-slate-900 text-[10px] font-black',
                      isProviderConfigured(p.id) ? 'bg-emerald-200 text-emerald-950' : 'bg-slate-200 text-slate-600'
                    ]"
                  >
                    {{
                      clearedProviders[p.id]
                        ? 'Kaldırılacak'
                        : keyInputs[p.id].trim()
                          ? 'Yeni Anahtar'
                          : settings?.provider_keys_status?.[p.id]?.configured
                            ? settings.provider_keys_status[p.id].masked
                            : 'Tanımsız'
                    }}
                  </span>
                </div>

                <div class="relative">
                  <input
                    v-model="keyInputs[p.id]"
                    :type="showKey[p.id] ? 'text' : 'password'"
                    :placeholder="settings?.provider_keys_status?.[p.id]?.configured && !clearedProviders[p.id] ? 'Değiştirmek için yeni anahtar girin' : p.placeholder"
                    autocomplete="off"
                    @input="onTokenInput(p.id)"
                    class="w-full px-3 py-2 pr-9 rounded-xl border-2 border-slate-900 text-xs font-mono bg-white outline-none focus:ring-2 focus:ring-sky-400"
                  />
                  <button
                    type="button"
                    @click="showKey[p.id] = !showKey[p.id]"
                    class="absolute right-2.5 top-1/2 -translate-y-1/2 text-xs cursor-pointer"
                    :title="showKey[p.id] ? 'Gizle' : 'Göster'"
                  >
                    {{ showKey[p.id] ? '🙈' : '👁️' }}
                  </button>
                </div>
              </div>

              <div class="flex items-center justify-between gap-2 min-h-[24px]">
                <span v-if="providerErrors[p.id]" class="text-[11px] font-bold text-rose-700 leading-tight">
                  ⚠️ {{ providerErrors[p.id] }}
                </span>
                <span v-else-if="(modelsByProvider[p.id]?.length || 0) > 0" class="text-[11px] font-black text-emerald-700">
                  ✓ {{ modelsByProvider[p.id]?.length }} model hazır
                </span>
                <span v-else class="text-[11px] font-bold text-slate-400">
                  Anahtar girilmedi
                </span>

                <button
                  v-if="isProviderConfigured(p.id)"
                  type="button"
                  @click="handleClearProviderKey(p.id)"
                  class="px-2 py-0.5 rounded-lg bg-rose-100 hover:bg-rose-200 border border-slate-900 text-[10px] font-black text-rose-900 cursor-pointer shrink-0"
                  title="Anahtarı Kaldır"
                >
                  Kaldır
                </button>
              </div>
            </div>
          </div>
        </section>

        <!-- 2. ADIM: AKTİF MODEL SEÇİMİ (SELECTBOX) -->
        <section class="bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 class="text-base font-black text-slate-900">🤖 Aktif Yapay Zeka Modeli</h3>
              <p class="text-xs font-bold text-slate-600 mt-0.5">
                Tüm proje ve kod üretimlerinde kullanılacak modeli listeden seçin.
              </p>
            </div>
            <span
              v-if="hasAnyUsableModel"
              class="px-3 py-1 rounded-full bg-sky-100 border-2 border-slate-900 text-xs font-black text-sky-950"
            >
              {{ availableModels.length }} Kullanılabilir Model
            </span>
          </div>

          <div v-if="hasAnyUsableModel" class="space-y-2">
            <select
              v-model="defaultModel"
              class="w-full px-4 py-3 rounded-2xl border-2 border-slate-900 bg-[#f0f9ff] text-sm font-black text-slate-900 outline-none focus:ring-2 focus:ring-sky-400 cursor-pointer"
            >
              <optgroup v-for="group in groupedModels" :key="group.id" :label="`${group.icon} ${group.name}`">
                <option v-for="m in group.models" :key="m.id" :value="m.id">
                  {{ m.name }}
                </option>
              </optgroup>
            </select>
          </div>

          <div
            v-else
            class="p-4 rounded-2xl bg-amber-50 border-2 border-dashed border-slate-900 text-xs font-bold text-slate-700 flex items-center gap-2.5"
          >
            <span class="text-xl">💡</span>
            <span>
              Modelleri listelemek ve seçmek için yukarıdan en az bir sağlayıcının (Gemini, OpenAI veya Anthropic) API anahtarını girin.
            </span>
          </div>
        </section>

        <!-- 3. ADIM: KOTA YÖNETİMİ -->
        <section class="bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-4">
          <h3 class="text-base font-black text-slate-900">📊 Günlük Kullanım Kotaları</h3>

          <div class="grid grid-cols-2 md:grid-cols-3 gap-3">
            <div>
              <label class="block text-[11px] font-black mb-1">Okul Öğrencisi Günlük Mesaj</label>
              <input v-model.number="stuDailyMsg" type="number" min="1" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
            </div>
            <div>
              <label class="block text-[11px] font-black mb-1">Okul Öğrencisi Günlük Proje</label>
              <input v-model.number="stuDailyProj" type="number" min="1" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
            </div>
            <div>
              <label class="block text-[11px] font-black mb-1">Kurum Varsayılan Mesaj</label>
              <input v-model.number="instDailyMsg" type="number" min="1" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
            </div>
            <div>
              <label class="block text-[11px] font-black mb-1">Kurum Varsayılan Proje</label>
              <input v-model.number="instDailyProj" type="number" min="1" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
            </div>
            <div>
              <label class="block text-[11px] font-black mb-1 text-sky-900">🏠 Bireysel Öğrenci Günlük Mesaj</label>
              <input v-model.number="indDailyMsg" type="number" min="1" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 bg-sky-50 text-xs font-bold" />
            </div>
            <div>
              <label class="block text-[11px] font-black mb-1 text-sky-900">🏠 Bireysel Öğrenci Günlük Proje</label>
              <input v-model.number="indDailyProj" type="number" min="1" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 bg-sky-50 text-xs font-bold" />
            </div>
          </div>

          <div class="pt-1">
            <button
              type="submit"
              :disabled="isSavingSettings"
              class="px-6 py-2.5 rounded-2xl bg-[#4ade80] hover:bg-emerald-400 border-2 border-slate-900 shadow-[0_3px_0_#15803d] active:translate-y-0.5 active:shadow-none font-black text-xs cursor-pointer disabled:opacity-50"
            >
              {{ isSavingSettings ? '⏳ Kaydediliyor...' : '💾 Ayarları Kaydet' }}
            </button>
          </div>
        </section>
      </form>

      <!-- SEKME 3: İSTATİSTİKLER -->
      <div v-else-if="activeTab === 'stats'" class="space-y-4">
        <div v-if="stats" class="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div class="bg-white rounded-2xl p-4 border-2 border-slate-900">
            <div class="text-xs font-bold text-slate-500">Toplam Kurum</div>
            <div class="text-2xl font-black">{{ stats.institutions_total }}</div>
          </div>
          <div class="bg-white rounded-2xl p-4 border-2 border-slate-900">
            <div class="text-xs font-bold text-slate-500">Aktif Kurum</div>
            <div class="text-2xl font-black text-emerald-700">{{ stats.institutions_active }}</div>
          </div>
          <div class="bg-white rounded-2xl p-4 border-2 border-slate-900">
            <div class="text-xs font-bold text-slate-500">Toplam Kayıtlı Proje Sayısı</div>
            <div class="text-2xl font-black">{{ stats.projects_total_count }}</div>
          </div>
          <div class="bg-white rounded-2xl p-4 border-2 border-slate-900">
            <div class="text-xs font-bold text-slate-500">Öğrenci Hesap Sayısı</div>
            <div class="text-2xl font-black">{{ stats.users_by_role?.student || 0 }}</div>
          </div>
        </div>

        <div v-if="stats" class="bg-[#fefce8] rounded-2xl p-4 border-2 border-slate-900 space-y-2">
          <h4 class="text-sm font-black">🏠 Bireysel Kullanım Özeti</h4>
          <div class="grid grid-cols-2 md:grid-cols-4 gap-2.5 text-xs font-bold">
            <div class="bg-white rounded-xl p-3 border border-slate-900">
              <div class="text-slate-500">Bireysel Öğrenci</div>
              <div class="text-xl font-black text-sky-800">{{ stats.individual_students_count ?? 0 }}</div>
            </div>
            <div class="bg-white rounded-xl p-3 border border-slate-900">
              <div class="text-slate-500">Bireysel Veli</div>
              <div class="text-xl font-black text-emerald-800">{{ stats.individual_parents_count ?? 0 }}</div>
            </div>
            <div class="bg-white rounded-xl p-3 border border-slate-900">
              <div class="text-slate-500">Bireysel Kayıtlı Proje</div>
              <div class="text-xl font-black">{{ stats.individual_projects_count ?? 0 }}</div>
            </div>
            <div class="bg-white rounded-xl p-3 border border-slate-900">
              <div class="text-slate-500">AI Üretim (Proje / Mesaj)</div>
              <div class="text-sm font-black mt-1">
                {{ stats.individual_usage?.total_projects_generated ?? 0 }} proje / {{ stats.individual_usage?.total_messages ?? 0 }} mesaj
              </div>
            </div>
          </div>
        </div>

        <div class="bg-white rounded-2xl p-4 border-2 border-slate-900">
          <h4 class="text-sm font-black mb-2">Kurum Bazlı Toplam Kullanım</h4>
          <div v-for="u in stats?.institution_usage || []" :key="u.institution_id" class="text-xs font-bold py-1 border-b border-slate-100">
            Kurum ID: <code class="font-mono">{{ u.institution_id }}</code> — Üretilen Proje: <strong>{{ u.total_projects_generated }}</strong>, Mesaj: <strong>{{ u.total_messages }}</strong>, Token: <strong>{{ u.total_tokens }}</strong>
          </div>
        </div>
      </div>

      <!-- SEKME 4: DENETİM & AI LOGLARI -->
      <div v-else class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div class="bg-white rounded-3xl p-4 border-2 border-slate-900 max-h-[70vh] overflow-y-auto space-y-2">
          <h4 class="text-sm font-black">🛡️ Sistem Denetim Kayıtları</h4>
          <div v-for="l in auditLogs" :key="l.id" class="p-2 rounded-xl bg-slate-50 border border-slate-300 text-xs font-bold">
            <span class="font-black">{{ l.action }}</span> • Rol: {{ l.actor_role }} • Kurum: {{ l.institution_id || 'Global' }}
          </div>
        </div>

        <div class="bg-white rounded-3xl p-4 border-2 border-slate-900 max-h-[70vh] overflow-y-auto space-y-2">
          <div class="flex justify-between items-center">
            <h4 class="text-sm font-black">🤖 AI Çağrı Logları ({{ aiLogs.length }})</h4>
            <button type="button" @click="handleClearAILogs" class="px-2.5 py-1 rounded-lg bg-rose-100 border border-slate-900 text-[11px] font-black cursor-pointer">
              Temizle
            </button>
          </div>
          <div v-for="al in aiLogs" :key="al.id" class="p-2.5 rounded-xl bg-slate-50 border border-slate-300 text-xs font-bold">
            <div><strong>{{ al.model }}</strong> ({{ al.status }}) • {{ al.duration_ms }}ms • Token: {{ al.total_tokens ?? 0 }}</div>
            <div class="text-[11px] text-slate-500">{{ al.timestamp }} • {{ al.user_goal }}</div>
          </div>
        </div>
      </div>
    </main>
  </div>
</template>
