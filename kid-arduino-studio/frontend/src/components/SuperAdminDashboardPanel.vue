<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { api } from '../api/client';
import type { AuthUser } from '../types/auth';
import type { AILogEntry } from '../types/project';

defineProps<{
  user: AuthUser | null;
}>();

defineEmits<{
  (e: 'logout'): void;
}>();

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

// Ayar Formu (Sunucu Tarafı Modeller, Kotalar ve API Anahtarları)
const defaultModel = ref('');
const allowedModelsText = ref('');
const ollamaUrl = ref('');
const stuDailyMsg = ref(25);
const stuDailyProj = ref(10);
const instDailyMsg = ref(500);
const instDailyProj = ref(200);
const indDailyMsg = ref(20);
const indDailyProj = ref(8);
const geminiKeyInput = ref('');
const openaiKeyInput = ref('');
const anthropicKeyInput = ref('');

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

    defaultModel.value = cfg.default_model;
    allowedModelsText.value = (cfg.allowed_models || []).join(', ');
    ollamaUrl.value = cfg.ollama_url || '';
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
    msgBanner.value = `${inst.name} durumu '${nextStatus}' olarak güncellendi.`;
    await loadAll();
  } catch (err: any) {
    errBanner.value = err?.message || 'Durum değiştirilemedi.';
  }
}

async function handleSaveSettings() {
  errBanner.value = '';
  const allowedList = allowedModelsText.value
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);

  const providerKeys: Record<string, string> = {};
  if (geminiKeyInput.value.trim()) providerKeys.gemini = geminiKeyInput.value.trim();
  if (openaiKeyInput.value.trim()) providerKeys.openai = openaiKeyInput.value.trim();
  if (anthropicKeyInput.value.trim()) providerKeys.anthropic = anthropicKeyInput.value.trim();

  try {
    await api.updateSuperAdminSettings({
      default_model: defaultModel.value,
      allowed_models: allowedList,
      ollama_url: ollamaUrl.value,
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
    geminiKeyInput.value = '';
    openaiKeyInput.value = '';
    anthropicKeyInput.value = '';
    msgBanner.value = 'AI modelleri, kotalar ve sunucu anahtarları güvenle kaydedildi!';
    await loadAll();
  } catch (err: any) {
    errBanner.value = err?.message || 'Ayarlar kaydedilemedi.';
  }
}

async function handleClearAILogs() {
  await api.clearAILogs();
  aiLogs.value = [];
}

onMounted(() => {
  void loadAll();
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
          <h1 class="text-lg sm:text-xl font-black text-slate-900">Sistem Yönetimi (Super Admin)</h1>
          <p class="text-xs font-extrabold text-slate-700">
            KVKK Korumalı: Öğrenci/veli kişisel verisi, proje içeriği ve medya bu rolde kapalıdır.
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
            { id: 'settings', label: '🤖 AI Modeller, Kotalar & Anahtarlar' },
            { id: 'stats', label: '📊 Agregre İstatistikler' },
            { id: 'logs', label: '🛠️ Meta Audit & AI Logları' }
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
            <div class="text-[11px] font-black text-slate-600">İlk Okul Müdürü Hesabı (Opsiyonel)</div>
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

      <!-- SEKME 2: SİSTEM AYARLARI, KOTALAR VE SUNUCU TARAFINDA SAKLANAN ANAHTARLAR -->
      <form v-else-if="activeTab === 'settings'" @submit.prevent="handleSaveSettings" class="bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-4">
        <h3 class="text-base font-black">🤖 Sunucu Tarafı AI Model ve Kota Yönetimi</h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-black mb-1">Varsayılan Aktif Model</label>
            <input v-model="defaultModel" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-mono font-bold" />
          </div>
          <div>
            <label class="block text-xs font-black mb-1">Yerel Ollama Sunucu URL</label>
            <input v-model="ollamaUrl" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-mono font-bold" />
          </div>
        </div>

        <div>
          <label class="block text-xs font-black mb-1">İzinli AI Modelleri (Virgülle Ayırın)</label>
          <input v-model="allowedModelsText" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-mono font-bold" />
        </div>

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

        <div class="p-4 rounded-2xl bg-slate-50 border-2 border-slate-900 space-y-2.5">
          <div class="text-xs font-black">🔑 Bulut Sağlayıcı API Anahtarları (Yalnızca Sunucu Veritabanında Saklanır)</div>
          <div class="grid grid-cols-1 md:grid-cols-3 gap-2.5">
            <div>
              <label class="block text-[11px] font-bold mb-1">
                Gemini ({{ settings?.provider_keys_status?.gemini?.masked || 'Tanımsız' }})
              </label>
              <input v-model="geminiKeyInput" type="password" placeholder="Değiştirmek için yeni key girin" class="w-full px-3 py-2 rounded-xl border border-slate-900 text-xs font-mono bg-white" />
            </div>
            <div>
              <label class="block text-[11px] font-bold mb-1">
                OpenAI ({{ settings?.provider_keys_status?.openai?.masked || 'Tanımsız' }})
              </label>
              <input v-model="openaiKeyInput" type="password" placeholder="Değiştirmek için yeni key girin" class="w-full px-3 py-2 rounded-xl border border-slate-900 text-xs font-mono bg-white" />
            </div>
            <div>
              <label class="block text-[11px] font-bold mb-1">
                Anthropic ({{ settings?.provider_keys_status?.anthropic?.masked || 'Tanımsız' }})
              </label>
              <input v-model="anthropicKeyInput" type="password" placeholder="Değiştirmek için yeni key girin" class="w-full px-3 py-2 rounded-xl border border-slate-900 text-xs font-mono bg-white" />
            </div>
          </div>
        </div>

        <button type="submit" class="px-6 py-2.5 rounded-2xl bg-[#4ade80] border-2 border-slate-900 shadow-[0_3px_0_#15803d] font-black text-xs cursor-pointer">
          💾 Sunucu Ayarlarını Kaydet
        </button>
      </form>

      <!-- SEKME 3: AGREGE İSTATİSTİKLER -->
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
          <h4 class="text-sm font-black">🏠 Bireysel (B2C) Agregre Kullanım Özeti (Kişisel Veri & İçerik Gizli)</h4>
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
          <h4 class="text-sm font-black mb-2">Kurum Bazlı Toplam Kullanım (İçerik Gizli)</h4>
          <div v-for="u in stats?.institution_usage || []" :key="u.institution_id" class="text-xs font-bold py-1 border-b border-slate-100">
            Kurum ID: <code class="font-mono">{{ u.institution_id }}</code> — Üretilen Proje: <strong>{{ u.total_projects_generated }}</strong>, Mesaj: <strong>{{ u.total_messages }}</strong>, Token: <strong>{{ u.total_tokens }}</strong>
          </div>
        </div>
      </div>

      <!-- SEKME 4: META AUDIT & REDACTED AI LOGS -->
      <div v-else class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div class="bg-white rounded-3xl p-4 border-2 border-slate-900 max-h-[70vh] overflow-y-auto space-y-2">
          <h4 class="text-sm font-black">🛡️ Sistem Meta Denetim Kayıtları (Kişisel Veri İçermez)</h4>
          <div v-for="l in auditLogs" :key="l.id" class="p-2 rounded-xl bg-slate-50 border border-slate-300 text-xs font-bold">
            <span class="font-black">{{ l.action }}</span> • Rol: {{ l.actor_role }} • Kurum: {{ l.institution_id || 'Global' }}
          </div>
        </div>

        <div class="bg-white rounded-3xl p-4 border-2 border-slate-900 max-h-[70vh] overflow-y-auto space-y-2">
          <div class="flex justify-between items-center">
            <h4 class="text-sm font-black">🤖 Maskelenmiş AI Çağrı Logları ({{ aiLogs.length }})</h4>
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
