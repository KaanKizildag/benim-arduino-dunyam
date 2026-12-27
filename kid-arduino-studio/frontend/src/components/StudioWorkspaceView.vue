<template>
  <div class="h-screen max-h-screen doodle-bg flex flex-col font-sans text-slate-800 antialiased selection:bg-indigo-500 selection:text-white overflow-hidden">
    
    <!-- 1. ÜST NAVİGASYON -->
    <TopNavigation
      :currentStep="currentStep"
      :inventoryCount="selectedInventory.length"
      :projectsCount="savedProjects.length"
      :autoSave="autoSave"
      :userDisplayName="user?.display_name"
      :userAvatar="user?.avatar"
      :institutionName="user?.institution_name"
      :remainingProjects="user?.quota?.remaining_projects ?? null"
      :canSubmitProject="canSubmitCurrentProject"
      :showBackToPanel="user?.role !== 'student'"
      :isIndividualStudent="isIndividualStudent"
      :unreadNotificationsCount="studentUnreadNotifications"
      @go-step="currentStep = $event"
      @open-projects="isProjectsOpen = true"
      @open-ideas="isIdeasOpen = true"
      @open-inventory="isInventoryOpen = true"
      @open-parent-pairing="isParentPairingOpen = true"
      @toggle-auto-save="toggleAutoSave"
      @reset-or-close="handleResetProject"
      @submit-to-teacher="handleSubmitProjectToTeacher"
      @back-to-panel="$emit('back-to-panel')"
      @logout="$emit('logout')"
    />

    <!-- Kısa Durum / Onaya Gönderildi Bildirimi -->
    <div
      v-if="toastMessage"
      class="mx-auto mt-2 px-4 py-2 rounded-2xl bg-emerald-200 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] text-xs font-black text-slate-950 flex items-center gap-2 z-30"
    >
      <span>🎉</span>
      <span>{{ toastMessage }}</span>
    </div>

    <!-- 2. ANA İÇERİK: MEVCUT 4 AŞAMALI ÇOCUK AKIŞI -->
    <main class="flex-1 w-full overflow-y-auto flex flex-col items-center justify-start relative">
      
      <Page1HayalEt
        v-if="currentStep === 1"
        :isGenerating="isGenerating"
        :inventoryCount="selectedInventory.length"
        :selectedInventory="selectedInventory"
        :activeModelName="activeModelLabel"
        :streamData="streamData"
        @open-inventory="isInventoryOpen = true"
        @open-ideas="isIdeasOpen = true"
        @generate="handleGenerateProject"
        @cancel-generate="handleCancelGenerate"
      />

      <Page2DevreyiKur
        v-else-if="currentStep === 2"
        :netlist="currentProject.netlist"
        :baglantiAdimlari="currentProject.baglanti_adimlari"
        :gerekliParcalar="currentProject.gerekli_parcalar"
        :selectedInventory="selectedInventory"
        :isGeneratingLogic="isGeneratingLogic"
        :verification="currentProject.verification"
        :autoSave="autoSave"
        @next-page="currentStep = 3"
        @prev-page="currentStep = 1"
        @open-inventory="isInventoryOpen = true"
        @open-revision="isRevisionOpen = true"
        @save-project="saveCurrentProjectToHistory(currentPromptText, 'AI Tasarımım ⭐')"
      />

      <Page3NasilCalisacak
        v-else-if="currentStep === 3"
        :projectName="currentProject.proje_adi"
        :netlist="currentProject.netlist"
        :akisDiyagrami="currentProject.akis_diyagrami"
        :akisAdimi="currentProject.akis_adimlari"
        :arduinoKodu="currentProject.arduino_kodu"
        :isGeneratingLogic="isGeneratingLogic"
        :verification="currentProject.verification"
        @next-page="currentStep = 4"
        @prev-page="currentStep = 2"
        @open-code-modal="isCodeModalOpen = true"
      />

      <Page4Calistir
        v-else-if="currentStep === 4"
        :isUploading="isUploading || isHealingCode"
        :uploadResult="uploadResult"
        :availablePorts="availablePorts"
        :arduinoCode="currentProject.arduino_kodu"
        :projectName="currentProject.proje_adi"
        :netlist="currentProject.netlist"
        @prev-page="currentStep = 3"
        @refresh-ports="fetchPorts"
        @upload="handleUpload"
        @webserial-result="handleWebSerialResult"
      />

    </main>

    <!-- 3. MODALLAR -->
    <ProjelerimModal
      :isOpen="isProjectsOpen"
      :projects="savedProjects"
      :activeProjectId="currentProjectId"
      :isIndividualStudent="isIndividualStudent"
      :hasActiveConsent="Boolean(user?.has_active_consent)"
      @close="isProjectsOpen = false"
      @save-current="saveCurrentProjectToHistory(currentPromptText, 'Kaydedilen Projem ⭐')"
      @delete-project="handleDeleteSavedProject"
      @select-project="handleSelectSavedProject"
    />

    <ParentPairingModal
      v-if="isIndividualStudent"
      :isOpen="isParentPairingOpen"
      @close="isParentPairingOpen = false"
      @updated="handleParentPairingUpdated"
    />

    <MalzemeCantasiModal
      :isOpen="isInventoryOpen"
      :selectedInventory="selectedInventory"
      @close="isInventoryOpen = false"
      @open-ideas="isIdeasOpen = true"
      @save="onSaveInventory"
      @use-idea="onUseInventoryIdea"
    />

    <ProjeFikirleriModal
      :isOpen="isIdeasOpen"
      :selectedInventory="selectedInventory"
      @close="isIdeasOpen = false"
      @open-inventory="isIdeasOpen = false; isInventoryOpen = true"
      @use-idea="onUseInventoryIdea"
    />

    <AIRevisionModal
      :isOpen="isRevisionOpen"
      :projectName="currentProject.proje_adi"
      :isRevising="isRevising"
      :streamData="streamData"
      @close="isRevisionOpen = false"
      @revise="handleReviseProject"
      @cancel="handleCancelGenerate"
    />

    <CodePeekModal
      :isOpen="isCodeModalOpen"
      :code="currentProject.arduino_kodu"
      :projectName="currentProject.proje_adi"
      @close="isCodeModalOpen = false"
    />

    <!-- Yükleme Sonuç & Self-Healing Modalı -->
    <div
      v-if="uploadModalResult"
      class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs"
      @click.self="closeUploadModal"
    >
      <div class="bg-white border-[3px] border-slate-900 rounded-[32px] p-6 sm:p-8 max-w-md w-full shadow-[0_12px_0_rgba(15,23,42,0.25)] text-center flex flex-col items-center">
        <div class="text-6xl mb-2" :class="uploadModalResult.success ? 'animate-bounce' : ''">
          {{ uploadModalResult.success ? '🎉' : uploadModalResult.can_heal ? '🛠️' : '🔌' }}
        </div>
        <h3 class="text-xl font-black text-slate-900 mb-1">
          {{
            uploadModalResult.success
              ? 'Harika Bir Başarı!'
              : uploadModalResult.can_heal
                ? 'Kodda Küçük Bir Hata Var'
                : 'Bağlantı Kontrolü'
          }}
        </h3>
        <p class="text-xs text-slate-600 font-bold mb-4 leading-relaxed">
          {{ uploadModalResult.message }}
        </p>

        <pre
          v-if="!uploadModalResult.success && uploadModalResult.error"
          class="w-full max-h-32 overflow-auto text-left text-[11px] font-mono bg-rose-50 text-rose-900 border-2 border-rose-300 rounded-2xl p-3 mb-4 whitespace-pre-wrap break-words select-text"
        >{{ uploadModalResult.error }}</pre>

        <div class="w-full flex flex-col gap-2.5">
          <button
            v-if="!uploadModalResult.success && uploadModalResult.can_heal"
            type="button"
            :disabled="isHealingCode"
            @click="handleHealAndRetryUpload"
            class="w-full py-3.5 rounded-full bg-[#fde047] hover:bg-[#facc15] border-2 border-slate-900 shadow-[0_4px_0_#ca8a04] active:translate-y-1 active:shadow-none text-slate-950 font-black text-sm transition cursor-pointer disabled:opacity-50 flex items-center justify-center gap-2"
          >
            <span v-if="isHealingCode" class="animate-spin">⚙️</span>
            <span v-else>🪄</span>
            <span>{{ isHealingCode ? 'AI Kodu Onarıyor ve Yüklüyor...' : 'AI ile Kodu Onar ve Tekrar Yükle' }}</span>
          </button>

          <button
            type="button"
            @click="closeUploadModal"
            :class="[
              'w-full py-3.5 rounded-full border-2 border-slate-900 active:translate-y-1 active:shadow-none font-black text-sm transition cursor-pointer',
              uploadModalResult.success
                ? 'bg-[#4ade80] hover:bg-[#22c55e] shadow-[0_4px_0_#15803d] text-slate-950'
                : 'bg-slate-100 hover:bg-slate-200 shadow-[0_3px_0_#0f172a] text-slate-900'
            ]"
          >
            {{ uploadModalResult.success ? 'Harika, Teşekkürler! 🚀' : 'Tamam, Kapat' }}
          </button>
        </div>
      </div>
    </div>

    <!-- AI Yanıt / Güvenlik / Kota Uyarısı Modalı -->
    <div
      v-if="aiErrorMessage"
      class="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-slate-900/75 backdrop-blur-xs select-none"
      @click.self="aiErrorMessage = null"
    >
      <div class="bg-white border-[3px] border-slate-900 rounded-[32px] p-5 sm:p-7 max-w-lg w-full max-h-[88vh] overflow-y-auto shadow-[0_14px_0_rgba(15,23,42,0.35)] flex flex-col items-center text-center">
        <div class="w-16 h-16 rounded-2xl bg-amber-100 border-2 border-slate-900 flex items-center justify-center text-3xl mb-3 shadow-[0_3px_0_#ca8a04]">
          {{ isSafetyViolation ? '🛡️' : '💡' }}
        </div>
        <h3 class="text-lg sm:text-xl font-black text-slate-900 mb-2">
          {{ isSafetyViolation ? 'Güvenlik Filtresi Uyarısı' : 'Mucit Asistanından Not' }}
        </h3>
        <p class="text-xs text-slate-800 bg-amber-50 border-2 border-amber-300 rounded-2xl p-4 font-bold mb-4 leading-relaxed w-full text-left whitespace-pre-line">
          {{ aiErrorMessage }}
        </p>

        <div v-if="isOffTopicPrompt" class="w-full flex flex-col gap-1.5 mb-4 text-left">
          <span class="text-[11px] font-black text-slate-600">Bu harika projelerden birini deneyebilirsin:</span>
          <button
            v-for="sug in sampleSuggestedPrompts"
            :key="sug"
            type="button"
            @click="applySuggestedPrompt(sug)"
            class="w-full px-3 py-2 rounded-xl bg-white hover:bg-[#fef08a] border-2 border-slate-900 text-xs font-black text-slate-800 cursor-pointer text-left flex items-center gap-2"
          >
            <span>⚡</span>
            <span class="truncate">{{ sug }}</span>
          </button>
        </div>

        <button
          type="button"
          @click="aiErrorMessage = null"
          class="w-full py-3 px-6 rounded-2xl bg-[#4ade80] hover:bg-[#22c55e] border-2 border-slate-900 text-slate-950 font-black text-sm shadow-[0_3px_0_#15803d] cursor-pointer transition"
        >
          Tamam, Devam Edelim! 🚀
        </button>
      </div>
    </div>

  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue';
import confetti from 'canvas-confetti';

import type { ProjeTasarimi, PortInfo, UploadResult, ModelsResponse } from '../types/project';
import type { AuthUser } from '../types/auth';
import TopNavigation from './TopNavigation.vue';
import ProjelerimModal from './ProjelerimModal.vue';
import MalzemeCantasiModal from './MalzemeCantasiModal.vue';
import Page1HayalEt, { type AIStreamProgress } from './Page1HayalEt.vue';
import Page2DevreyiKur from './Page2DevreyiKur.vue';
import Page3NasilCalisacak from './Page3NasilCalisacak.vue';
import Page4Calistir from './Page4Calistir.vue';
import CodePeekModal from './CodePeekModal.vue';
import ProjeFikirleriModal from './ProjeFikirleriModal.vue';
import AIRevisionModal from './AIRevisionModal.vue';
import ParentPairingModal from './ParentPairingModal.vue';
import { api } from '../api/client';
import { useSavedProjects } from '../composables/useSavedProjects';

const props = defineProps<{
  user: AuthUser | null;
}>();

const emit = defineEmits<{
  (e: 'logout'): void;
  (e: 'back-to-panel'): void;
  (e: 'refresh-user'): void;
}>();

function createEmptyProject(): ProjeTasarimi {
  return {
    proje_adi: 'Yeni Proje Bekleniyor...',
    karsilama_mesaji: '1. Hayal Et ekranından yapmak istediğin projeyi yaz!',
    gerekli_parcalar: ['ARDUINO_UNO', 'BREADBOARD'],
    netlist: { board: 'arduino-uno', components: [], connections: [] },
    baglanti_adimlari: [],
    akis_adimlari: null,
    akis_diyagrami: {
      dugumler: [
        { id: 'n1', tip: 'baslangic', metin: '1. Hayal Et ekranından projeni yaz', parcalar: [] },
        { id: 'n2', tip: 'kurulum', metin: 'Devre şeması ve kodun otomatik hazırlanır', parcalar: [] },
        { id: 'n3', tip: 'eylem', metin: 'Projenin gerçek çalışma akışı burada görünür', parcalar: [] }
      ],
      baglantilar: [
        { kaynak: 'n1', hedef: 'n2', etiket: null },
        { kaynak: 'n2', hedef: 'n3', etiket: null }
      ]
    },
    arduino_kodu: '// Henüz bir proje oluşturulmadı.\nvoid setup() {}\nvoid loop() {}\n',
    verification: undefined
  };
}

const currentStep = ref(1);
const currentProjectId = ref('');
const currentProject = ref<ProjeTasarimi>(createEmptyProject());
const currentPromptText = ref('');
const toastMessage = ref('');

const selectedInventory = ref<string[]>([
  'ARDUINO_UNO',
  'BREADBOARD',
  'LED_RED',
  'RESISTOR_220',
  'LDR_SENSOR',
  'BUZZER'
]);

const activeServerModel = ref('AI Mucit');
const availablePorts = ref<PortInfo[]>([]);

const isProjectsOpen = ref(false);
const isInventoryOpen = ref(false);
const isIdeasOpen = ref(false);
const isParentPairingOpen = ref(false);
const studentUnreadNotifications = ref(0);
const isRevisionOpen = ref(false);
const isRevising = ref(false);
const isCodeModalOpen = ref(false);
const isGenerating = ref(false);
const isGeneratingLogic = ref(false);
const isUploading = ref(false);
const isHealingCode = ref(false);
const lastUploadPort = ref('auto');
const uploadResult = ref<UploadResult | null>(null);
const uploadModalResult = ref<UploadResult | null>(null);
const aiErrorMessage = ref<string | null>(null);
const streamData = ref<AIStreamProgress | null>(null);
const currentAbortController = ref<AbortController | null>(null);

const autoSave = ref(localStorage.getItem('kid_arduino_auto_save') !== 'false');

function toggleAutoSave() {
  autoSave.value = !autoSave.value;
  localStorage.setItem('kid_arduino_auto_save', autoSave.value ? 'true' : 'false');
}

const activeModelLabel = computed(() => activeServerModel.value || 'AI Mucit');

const isIndividualStudent = computed(() => {
  return Boolean(
    props.user?.role === 'student' &&
    props.user?.account_type === 'individual' &&
    !props.user?.institution_id
  );
});

const canSubmitCurrentProject = computed(() => {
  return Boolean(
    props.user?.role === 'student' &&
    currentProject.value.netlist &&
    currentProject.value.netlist.components.length > 0
  );
});

const isSafetyViolation = computed(() => {
  return Boolean(
    aiErrorMessage.value?.includes('Güvenlik Filtresi') ||
    aiErrorMessage.value?.includes('🛡️')
  );
});

const isOffTopicPrompt = computed(() => {
  return Boolean(
    aiErrorMessage.value?.includes('Proje Fikri') ||
    aiErrorMessage.value?.includes('Sağlık Sorusu') ||
    aiErrorMessage.value?.includes('💡') ||
    aiErrorMessage.value?.includes('🌤️')
  );
});

const sampleSuggestedPrompts = [
  'Karanlıkta otomatik yanan gece lambası devresi (LDR ile)',
  'Mesafe 10 cm altına inince ses çıkaran park sensörü devresi',
  'Hırsız algılayan hareket alarmlı devre (PIR sensörü ve LED)',
  'Sıcaklık ve nem gösteren mini hava istasyonu devresi'
];

function applySuggestedPrompt(prompt: string) {
  aiErrorMessage.value = null;
  currentStep.value = 1;
  void handleGenerateProject(prompt);
}

function handleCancelGenerate() {
  if (currentAbortController.value) {
    try {
      currentAbortController.value.abort();
    } catch {
      // ignore
    }
    currentAbortController.value = null;
  }
  isGenerating.value = false;
  isGeneratingLogic.value = false;
  isRevising.value = false;
  streamData.value = null;
}

function handleResetProject() {
  currentProject.value = createEmptyProject();
  currentProjectId.value = '';
  currentPromptText.value = '';
  currentStep.value = 1;
}

async function onSaveInventory(updated: string[]) {
  selectedInventory.value = [...updated];
  if (isIndividualStudent.value) {
    try {
      const saved = await api.saveStudentInventory(updated);
      selectedInventory.value = saved;
    } catch {
      // ignore offline/transient error
    }
  }
}

async function fetchStudentNotificationsCount() {
  if (!isIndividualStudent.value) return;
  try {
    const info = await api.getNotifications();
    studentUnreadNotifications.value = info.unread_count || 0;
  } catch {
    studentUnreadNotifications.value = 0;
  }
}

function handleParentPairingUpdated() {
  void fetchStudentNotificationsCount();
  emit('refresh-user');
}

function onUseInventoryIdea(payload: { inventory: string[]; prompt: string }) {
  selectedInventory.value = [...payload.inventory];
  currentStep.value = 1;
  void handleGenerateProject(payload.prompt);
}

const {
  savedProjects,
  fetchSavedProjects,
  saveCurrentProjectToHistory,
  handleDeleteSavedProject,
  handleSelectSavedProject,
} = useSavedProjects(
  currentProject,
  currentProjectId,
  currentPromptText,
  currentStep,
  isProjectsOpen
);

async function handleSubmitProjectToTeacher() {
  let pid = currentProjectId.value;
  if (!pid) {
    const saved = await saveCurrentProjectToHistory(currentPromptText.value, 'AI Tasarımım ✨', 'submitted');
    pid = saved?.id || '';
  } else {
    try {
      await api.submitProject(pid);
    } catch (err: any) {
      aiErrorMessage.value = err?.message || 'Proje gönderilemedi.';
      return;
    }
  }
  if (pid) {
    await fetchSavedProjects();
    toastMessage.value = isIndividualStudent.value
      ? 'Projen velinle başarıyla paylaşıldı! Velin panelinden inceleyip sana tebrik notu yazabilir 🎉'
      : 'Projen öğretmenine başarıyla gönderildi! Öğretmenin inceleyip onaylayabilir 🌟';
    setTimeout(() => {
      toastMessage.value = '';
    }, 4500);
  }
}

async function fetchServerModelInfo() {
  try {
    const data: ModelsResponse = await api.getModels();
    activeServerModel.value = data.default_model || 'AI Mucit';
  } catch {
    activeServerModel.value = 'AI Mucit';
  }
}

async function fetchStudentClassInventory() {
  if (props.user?.role !== 'student') return;
  try {
    const inv = await api.getStudentInventory();
    if (inv.length > 0) {
      selectedInventory.value = inv;
    }
  } catch {
    // ignore
  }
}

async function fetchPorts() {
  try {
    const ports = await api.getPorts();
    availablePorts.value = (ports as any) || [];
  } catch {
    availablePorts.value = [];
  }
}

async function handleGenerateProject(prompt: string) {
  isGenerating.value = true;
  isGeneratingLogic.value = false;
  aiErrorMessage.value = null;
  currentPromptText.value = prompt;

  streamData.value = {
    stageIndex: 0,
    stageTitle: '1. Proje Fikrin Analiz Ediliyor',
    stageSubtitle: 'AI Mucit devreni kurgulamaya başladı...',
    projectName: undefined,
    discoveredComponents: [],
    wireCount: 0,
    codeLines: 0,
    progressPercent: 12
  };

  currentAbortController.value = new AbortController();
  let completedProject: ProjeTasarimi | null = null;
  let streamFailed = false;

  try {
    await api.generateStream(
      { prompt, inventory: selectedInventory.value },
      (data) => {
        if (data.type === 'stage' && streamData.value) {
          streamData.value.stageIndex = data.stageIndex;
          streamData.value.stageTitle = data.title;
          streamData.value.stageSubtitle = data.subtitle;
          if (typeof data.progressPercent === 'number') {
            streamData.value.progressPercent = data.progressPercent;
          }
        } else if (data.type === 'project_name' && streamData.value) {
          streamData.value.projectName = data.name;
        } else if (data.type === 'component_discovered' && streamData.value) {
          const exists = streamData.value.discoveredComponents.some((c) => c.id === data.id);
          if (!exists) {
            streamData.value.discoveredComponents.push({
              id: data.id,
              label: data.label,
              icon: data.icon,
              componentType: data.componentType,
              kind: data.kind
            });
          }
        } else if (data.type === 'wires_progress' && streamData.value) {
          streamData.value.wireCount = data.count;
          streamData.value.latestWire = data.latestWire;
        } else if (data.type === 'code_progress' && streamData.value) {
          streamData.value.codeLines = data.lines;
        } else if (data.type === 'complete') {
          completedProject = data.project as ProjeTasarimi;
          if (streamData.value) streamData.value.progressPercent = 100;
        } else if (data.type === 'error') {
          streamFailed = true;
          aiErrorMessage.value = data.message || 'Yapay zeka devreyi tam doğrulayamadı.';
        }
      },
      currentAbortController.value.signal
    );

    emit('refresh-user');

    if (streamFailed || !completedProject) {
      if (!aiErrorMessage.value) {
        aiErrorMessage.value = 'Yapay zeka projesi eksiksiz oluşturulamadı.';
      }
      currentProject.value = createEmptyProject();
      currentStep.value = 1;
      return;
    }

    const projChecked = completedProject as ProjeTasarimi;
    if (!projChecked.netlist || !Array.isArray(projChecked.netlist.components) || projChecked.netlist.components.length === 0) {
      currentProject.value = createEmptyProject();
      currentStep.value = 1;
      aiErrorMessage.value = 'Yapay zeka geçerli bir devre şeması (netlist) döndürmedi.';
      return;
    }

    currentProject.value = projChecked;
    currentProjectId.value = '';
    if (autoSave.value && props.user?.role === 'student') {
      await saveCurrentProjectToHistory(prompt, 'AI Tasarımım ✨');
    }
    currentStep.value = 2;
  } catch (err: any) {
    if (err instanceof Error && err.name === 'AbortError') return;
    currentProject.value = createEmptyProject();
    currentStep.value = 1;
    aiErrorMessage.value = err?.message || 'Yapay zeka servisinden yanıt alınamadı.';
  } finally {
    currentAbortController.value = null;
    isGenerating.value = false;
    isGeneratingLogic.value = false;
  }
}

async function handleReviseProject(revisionPrompt: string) {
  isRevising.value = true;
  aiErrorMessage.value = null;

  streamData.value = {
    stageIndex: 0,
    stageTitle: '1. Revizyon Fikrin Analiz Ediliyor',
    stageSubtitle: 'Mevcut devrene yeni parçalar ve kodlar ekleniyor...',
    projectName: currentProject.value.proje_adi,
    discoveredComponents: [],
    wireCount: currentProject.value.netlist?.connections?.length || 0,
    codeLines: currentProject.value.arduino_kodu?.split('\n').length || 0,
    progressPercent: 15
  };

  currentAbortController.value = new AbortController();
  let completedProject: ProjeTasarimi | null = null;
  let streamFailed = false;

  try {
    await api.reviseStream(
      {
        current_project: currentProject.value,
        revision_prompt: revisionPrompt,
        inventory: selectedInventory.value,
      },
      (data) => {
        if (data.type === 'stage' && streamData.value) {
          streamData.value.stageIndex = data.stageIndex;
          streamData.value.stageTitle = data.title;
          streamData.value.stageSubtitle = data.subtitle;
          if (typeof data.progressPercent === 'number') {
            streamData.value.progressPercent = data.progressPercent;
          }
        } else if (data.type === 'complete') {
          completedProject = data.project as ProjeTasarimi;
          if (streamData.value) streamData.value.progressPercent = 100;
        } else if (data.type === 'error') {
          streamFailed = true;
          aiErrorMessage.value = data.message || 'Revizyon doğrulanamadı.';
        }
      },
      currentAbortController.value.signal
    );

    emit('refresh-user');

    if (streamFailed || !completedProject) {
      if (!aiErrorMessage.value) aiErrorMessage.value = 'Proje revizyonu tamamlanamadı.';
      return;
    }

    currentProject.value = completedProject;
    currentPromptText.value = `${currentPromptText.value} + ${revisionPrompt}`;
    isRevisionOpen.value = false;

    if (autoSave.value && props.user?.role === 'student') {
      await saveCurrentProjectToHistory(currentPromptText.value, 'AI Revizyon ✨');
    }

    confetti({ particleCount: 90, spread: 70, origin: { y: 0.6 } });
  } catch (err: any) {
    if (err instanceof Error && err.name === 'AbortError') return;
    aiErrorMessage.value = err?.message || 'Revizyon işleminde bir hata oluştu.';
  } finally {
    currentAbortController.value = null;
    isRevising.value = false;
  }
}

function closeUploadModal() {
  uploadModalResult.value = null;
}

function handleWebSerialResult(res: UploadResult) {
  uploadModalResult.value = res;
  if (res.success) {
    confetti({ particleCount: 120, spread: 80, origin: { y: 0.6 } });
  }
}

async function handleUpload(port: string) {
  isUploading.value = true;
  lastUploadPort.value = port || 'auto';
  uploadResult.value = null;
  uploadModalResult.value = null;
  try {
    const data = (await api.uploadCode(currentProject.value.arduino_kodu, lastUploadPort.value)) as UploadResult;
    uploadResult.value = data;
    // HEX_READY_FOR_WEBSERIAL durumunda Page4Calistir WebSerial flaşlamasını başlatır;
    // kutlama/hata modalını flaşlama tamamlandığında handleWebSerialResult açar.
    if (!data.hex) {
      uploadModalResult.value = data;
      if (data.success) {
        confetti({ particleCount: 120, spread: 80, origin: { y: 0.6 } });
      }
    }
  } catch (err: any) {
    const errResult: UploadResult = {
      success: false,
      status: 'SYSTEM_ERROR',
      message: err?.message || 'Arduino Uno kartına yükleme yapılırken hata oluştu.'
    };
    uploadResult.value = errResult;
    uploadModalResult.value = errResult;
  } finally {
    isUploading.value = false;
  }
}

async function handleHealAndRetryUpload() {
  const errDetail = uploadModalResult.value?.error || uploadModalResult.value?.message || 'Derleme hatası';
  isHealingCode.value = true;
  try {
    const res = await api.fixCode(
      currentProject.value.arduino_kodu,
      errDetail,
      currentProject.value.proje_adi || currentPromptText.value || ''
    );
    emit('refresh-user');
    if (!res?.fixed_code || res.fixed_code.trim() === currentProject.value.arduino_kodu.trim()) {
      uploadModalResult.value = {
        success: false,
        status: 'HEAL_UNCHANGED',
        message: 'Yapay zeka kodda otomatik bir düzeltme bulamadı. Kodu kontrol edebilir veya revizyon isteyebilirsin.',
        error: errDetail,
        can_heal: false,
      };
      return;
    }
    currentProject.value = {
      ...currentProject.value,
      arduino_kodu: res.fixed_code,
    };
    uploadModalResult.value = null;
    await handleUpload(lastUploadPort.value);
  } catch (err: any) {
    uploadModalResult.value = {
      success: false,
      status: 'HEAL_ERROR',
      message: err?.message || 'Kod otomatik onarılırken bir hata oluştu.',
      error: errDetail,
      can_heal: false,
    };
  } finally {
    isHealingCode.value = false;
  }
}

onMounted(() => {
  void fetchServerModelInfo();
  void fetchStudentClassInventory();
  void fetchStudentNotificationsCount();
  void fetchPorts();
  void fetchSavedProjects();
});
</script>
