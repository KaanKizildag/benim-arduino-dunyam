<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue';
import { api } from '../api/client';
import type { AuthUser, MediaItem } from '../types/auth';
import type { SavedProjectEntry } from '../types/project';

defineProps<{
  user: AuthUser | null;
}>();

defineEmits<{
  (e: 'open-studio'): void;
  (e: 'logout'): void;
}>();

const KIT_CATALOG = [
  { key: 'ARDUINO_UNO', label: 'Arduino Uno R3', icon: '🟦' },
  { key: 'BREADBOARD', label: 'Breadboard (Devre Tahtası)', icon: '🍞' },
  { key: 'LED_RED', label: 'Kırmızı LED', icon: '🔴' },
  { key: 'LED_GREEN', label: 'Yeşil LED', icon: '🟢' },
  { key: 'LED_YELLOW', label: 'Sarı LED', icon: '🟡' },
  { key: 'RESISTOR_220', label: '220Ω Koruma Direnci', icon: '🟤' },
  { key: 'RESISTOR_10K', label: '10kΩ Gerilim Bölücü Direnç', icon: '🟤' },
  { key: 'LDR_SENSOR', label: 'LDR Işık Sensörü', icon: '☀️' },
  { key: 'HCSR04', label: 'HC-SR04 Mesafe Sensörü', icon: '🦇' },
  { key: 'BUZZER', label: 'Piezo Buzzer', icon: '🔊' },
  { key: 'PUSH_BUTTON', label: 'Push Buton', icon: '🔘' },
  { key: 'SERVO_SG90', label: 'SG90 Servo Motor', icon: '🦾' },
  { key: 'PIR_SENSOR', label: 'PIR Hareket Sensörü', icon: '🚶' },
  { key: 'DHT11', label: 'DHT11 Sıcaklık & Nem', icon: '🌡️' },
  { key: 'LCD_16X2_I2C', label: '16x2 I2C LCD Ekran', icon: '📟' },
  { key: 'MOTOR_DRIVER_L293D', label: 'L293D Motor Sürücü', icon: '🚗' },
  { key: 'DC_MOTOR_5V', label: '5V DC Motor', icon: '🌀' },
];

const activeTab = ref<'students' | 'inventory' | 'projects'>('students');
const classes = ref<any[]>([]);
const selectedClassId = ref('');
const students = ref<any[]>([]);
const projects = ref<SavedProjectEntry[]>([]);
const inventoryMap = ref<Record<string, number>>({});
const statusBanner = ref('');
const errorBanner = ref('');
const resetPinResult = ref<{ name: string; pin: string } | null>(null);

// Proje Onay & Medya Yükleme
const teacherNotes = ref<Record<string, string>>({});
const mediaByProject = ref<Record<string, MediaItem[]>>({});
const uploadingProjectId = ref('');
const mediaCaption = ref<Record<string, string>>({});

const currentClass = computed(() => classes.value.find((c) => c.id === selectedClassId.value) || null);

const studentConsentLookup = computed(() => {
  const map: Record<string, boolean> = {};
  for (const s of students.value) {
    map[s.id] = Boolean(s.has_active_consent);
  }
  return map;
});

const classProjects = computed(() => {
  if (!selectedClassId.value) return projects.value;
  return projects.value.filter(
    (p) => !p.class_id || p.class_id === selectedClassId.value
  );
});

async function loadInitial() {
  errorBanner.value = '';
  try {
    classes.value = await api.getTeacherClasses();
    if (classes.value.length > 0 && !selectedClassId.value) {
      selectedClassId.value = classes.value[0].id;
    }
    projects.value = await api.getSavedProjects();
    for (const p of projects.value) {
      teacherNotes.value[p.id] = p.teacher_note || '';
      void fetchMediaForProject(p.id);
    }
  } catch (err: any) {
    errorBanner.value = err?.message || 'Öğretmen verileri yüklenemedi.';
  }
}

async function loadClassDetails(classId: string) {
  if (!classId) return;
  try {
    students.value = await api.getClassStudents(classId);
    const inv = await api.getClassInventory(classId);
    const nextMap: Record<string, number> = {};
    for (const item of inv.items) {
      nextMap[item.component_key] = item.quantity;
    }
    inventoryMap.value = nextMap;
  } catch (err: any) {
    errorBanner.value = err?.message || 'Sınıf detayları alınamadı.';
  }
}

watch(selectedClassId, (cid) => {
  if (cid) void loadClassDetails(cid);
});

async function handleRegenerateCode() {
  if (!selectedClassId.value) return;
  try {
    const res = await api.regenerateClassCode(selectedClassId.value);
    const target = classes.value.find((c) => c.id === selectedClassId.value);
    if (target) target.join_code = res.join_code;
    statusBanner.value = `Yeni sınıf giriş kodu oluşturuldu: ${res.join_code}`;
  } catch (err: any) {
    errorBanner.value = err?.message || 'Kod yenilenemedi.';
  }
}

async function handleResetPin(studentId: string) {
  errorBanner.value = '';
  try {
    const res = await api.resetStudentPin(studentId);
    resetPinResult.value = { name: res.display_name, pin: res.new_pin };
  } catch (err: any) {
    errorBanner.value = err?.message || 'PIN sıfırlanamadı.';
  }
}

function toggleInventoryItem(key: string) {
  if (inventoryMap.value[key]) {
    delete inventoryMap.value[key];
  } else {
    inventoryMap.value[key] = 10;
  }
}

async function handleSaveInventory() {
  if (!selectedClassId.value) return;
  errorBanner.value = '';
  const items = Object.entries(inventoryMap.value)
    .filter(([, qty]) => qty > 0)
    .map(([component_key, quantity]) => ({ component_key, quantity }));
  try {
    await api.updateClassInventory(selectedClassId.value, items);
    statusBanner.value = 'Sınıf elektronik envanteri kaydedildi! Öğrenciler artık bu parçaları görecek 🧰';
  } catch (err: any) {
    errorBanner.value = err?.message || 'Envanter kaydedilemedi.';
  }
}

async function handleApproveProject(projectId: string) {
  errorBanner.value = '';
  try {
    await api.approveProject(projectId, teacherNotes.value[projectId] || '');
    projects.value = await api.getSavedProjects();
    statusBanner.value = 'Proje "Öğretmen Onaylı" olarak işaretlendi ve veliye bildirim gönderildi! 🎉';
  } catch (err: any) {
    errorBanner.value = err?.message || 'Proje onaylanamadı.';
  }
}

async function fetchMediaForProject(projectId: string) {
  try {
    mediaByProject.value[projectId] = await api.getProjectMedia(projectId);
  } catch {
    mediaByProject.value[projectId] = [];
  }
}

async function handleMediaUpload(projectId: string, event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  uploadingProjectId.value = projectId;
  errorBanner.value = '';
  try {
    await api.uploadProjectMedia(projectId, file, mediaCaption.value[projectId] || '');
    mediaCaption.value[projectId] = '';
    await fetchMediaForProject(projectId);
    statusBanner.value = 'Fotoğraf/Video güvenle yüklendi (EXIF temizlendi) ve veliye bildirim iletildi! 📸';
  } catch (err: any) {
    errorBanner.value = err?.message || 'Medya yüklenemedi.';
  } finally {
    uploadingProjectId.value = '';
    input.value = '';
  }
}

onMounted(() => {
  void loadInitial();
});
</script>

<template>
  <div class="min-h-screen doodle-bg flex flex-col select-none">
    <!-- Üst Bar -->
    <header class="bg-[#7dd3fc] px-4 sm:px-6 py-3 border-b-[3px] border-slate-900 flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <div class="w-11 h-11 rounded-2xl bg-[#fef08a] border-2 border-slate-900 shadow-[0_3px_0_#0f172a] flex items-center justify-center text-2xl">
          👩‍🏫
        </div>
        <div>
          <h1 class="text-lg sm:text-xl font-black text-slate-900">Öğretmen Atölye Paneli</h1>
          <p class="text-xs font-extrabold text-slate-700">
            {{ user?.institution_name || 'Okul Atölyesi' }} • {{ user?.display_name }}
          </p>
        </div>
      </div>

      <div class="flex items-center gap-2">
        <button
          type="button"
          @click="$emit('open-studio')"
          class="px-4 py-2 rounded-2xl bg-[#fde047] hover:bg-[#fbbf24] border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none font-black text-xs text-slate-950 cursor-pointer"
        >
          🚀 Çocuk Stüdyosunu Aç
        </button>
        <button
          type="button"
          @click="$emit('logout')"
          class="px-3.5 py-2 rounded-2xl bg-rose-500 hover:bg-rose-600 border-2 border-slate-900 shadow-[0_3px_0_#9f1239] font-black text-xs text-white cursor-pointer"
        >
          🚪 Çıkış
        </button>
      </div>
    </header>

    <main class="max-w-6xl w-full mx-auto p-4 sm:p-6 space-y-4 flex-1">
      <div v-if="statusBanner" class="p-3 rounded-2xl bg-emerald-100 border-2 border-slate-900 text-xs font-black text-emerald-950 flex justify-between items-center">
        <span>✅ {{ statusBanner }}</span>
        <button type="button" @click="statusBanner = ''" class="font-black px-2 cursor-pointer">✕</button>
      </div>
      <div v-if="errorBanner" class="p-3 rounded-2xl bg-rose-100 border-2 border-slate-900 text-xs font-black text-rose-950 flex justify-between items-center">
        <span>⚠️ {{ errorBanner }}</span>
        <button type="button" @click="errorBanner = ''" class="font-black px-2 cursor-pointer">✕</button>
      </div>

      <!-- Sınıf Seçici & Sınıf Giriş Kodu Kartı -->
      <div class="bg-white rounded-3xl p-4 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap items-center gap-3">
          <label class="text-xs font-black text-slate-700">Atandığım Sınıflar:</label>
          <select
            v-model="selectedClassId"
            class="px-3.5 py-2 rounded-xl border-2 border-slate-900 font-black text-sm bg-[#f0f9ff]"
          >
            <option v-if="classes.length === 0" value="">Atanmış sınıf yok</option>
            <option v-for="c in classes" :key="c.id" :value="c.id">
              🏫 {{ c.name }} (Kod: {{ c.join_code }})
            </option>
          </select>
        </div>

        <div v-if="currentClass" class="flex items-center gap-2">
          <div class="px-4 py-2 rounded-2xl bg-[#fef08a] border-2 border-slate-900 font-black text-sm tracking-wider">
            Sınıf Kodu: <span class="text-indigo-800">{{ currentClass.join_code }}</span>
          </div>
          <button
            type="button"
            @click="handleRegenerateCode"
            class="px-3 py-2 rounded-xl bg-white hover:bg-slate-100 border-2 border-slate-900 shadow-[0_2px_0_#0f172a] font-black text-xs cursor-pointer"
          >
            🔄 Yeni Kod Üret
          </button>
        </div>
      </div>

      <!-- Sekmeler -->
      <div class="flex flex-wrap gap-2">
        <button
          type="button"
          @click="activeTab = 'students'"
          :class="[
            'px-4 py-2 rounded-2xl border-2 border-slate-900 font-black text-xs sm:text-sm cursor-pointer',
            activeTab === 'students' ? 'bg-[#fbbf24] shadow-[0_3px_0_#ca8a04]' : 'bg-white'
          ]"
        >
          🧑‍🚀 Öğrenciler & PIN Sıfırlama ({{ students.length }})
        </button>
        <button
          type="button"
          @click="activeTab = 'inventory'"
          :class="[
            'px-4 py-2 rounded-2xl border-2 border-slate-900 font-black text-xs sm:text-sm cursor-pointer',
            activeTab === 'inventory' ? 'bg-[#fbbf24] shadow-[0_3px_0_#ca8a04]' : 'bg-white'
          ]"
        >
          🧰 Sınıf Arduino Envanteri
        </button>
        <button
          type="button"
          @click="activeTab = 'projects'"
          :class="[
            'px-4 py-2 rounded-2xl border-2 border-slate-900 font-black text-xs sm:text-sm cursor-pointer',
            activeTab === 'projects' ? 'bg-[#fbbf24] shadow-[0_3px_0_#ca8a04]' : 'bg-white'
          ]"
        >
          📂 Öğrenci Projeleri & Medya ({{ classProjects.length }})
        </button>
      </div>

      <!-- SEKME 1: ÖĞRENCİLER & PIN SIFIRLA -->
      <div v-if="activeTab === 'students'" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        <div
          v-for="stu in students"
          :key="stu.id"
          class="bg-white rounded-2xl p-4 border-2 border-slate-900 shadow-[0_4px_0_#0f172a] flex items-center justify-between gap-3"
        >
          <div class="flex items-center gap-3 min-w-0">
            <span class="text-3xl">{{ stu.avatar || '🧑‍🚀' }}</span>
            <div class="min-w-0">
              <div class="font-black text-sm text-slate-900 truncate">{{ stu.display_name }}</div>
              <span
                :class="[
                  'inline-block mt-1 px-2 py-0.5 rounded-lg border border-slate-900 text-[10px] font-black',
                  stu.has_active_consent ? 'bg-emerald-100 text-emerald-900' : 'bg-amber-100 text-amber-900'
                ]"
              >
                {{ stu.has_active_consent ? '✅ Veli Medya Rızası Var' : '⏳ Veli Rızası Yok' }}
              </span>
            </div>
          </div>

          <button
            type="button"
            @click="handleResetPin(stu.id)"
            class="px-3 py-2 rounded-xl bg-sky-200 hover:bg-sky-300 border-2 border-slate-900 shadow-[0_2px_0_#0f172a] active:translate-y-0.5 active:shadow-none text-xs font-black cursor-pointer shrink-0"
          >
            🔑 PIN Sıfırla
          </button>
        </div>
      </div>

      <!-- SEKME 2: SINIF ENVANTERİ -->
      <div v-else-if="activeTab === 'inventory'" class="bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 class="text-base font-black text-slate-900">🧰 Sınıf Arduino Seti Parçaları</h3>
            <p class="text-xs font-bold text-slate-600">Seçtiğiniz parçalar bu sınıftaki öğrencilerin Malzeme Çantasına otomatik tanımlanır.</p>
          </div>
          <button
            type="button"
            @click="handleSaveInventory"
            class="px-5 py-2.5 rounded-2xl bg-[#4ade80] hover:bg-emerald-400 border-2 border-slate-900 shadow-[0_3px_0_#15803d] font-black text-xs cursor-pointer"
          >
            💾 Envanteri Kaydet
          </button>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2.5">
          <div
            v-for="part in KIT_CATALOG"
            :key="part.key"
            @click="toggleInventoryItem(part.key)"
            :class="[
              'p-3 rounded-2xl border-2 border-slate-900 flex items-center justify-between gap-2 cursor-pointer transition',
              inventoryMap[part.key] ? 'bg-[#fef08a] shadow-[0_2px_0_#0f172a]' : 'bg-slate-50 opacity-75'
            ]"
          >
            <div class="flex items-center gap-2 min-w-0">
              <span class="text-xl">{{ part.icon }}</span>
              <span class="text-xs font-black truncate">{{ part.label }}</span>
            </div>
            <input
              v-if="inventoryMap[part.key]"
              v-model.number="inventoryMap[part.key]"
              type="number"
              min="1"
              max="99"
              @click.stop
              class="w-14 px-2 py-1 rounded-lg border border-slate-900 text-xs font-black bg-white text-center"
            />
          </div>
        </div>
      </div>

      <!-- SEKME 3: ÖĞRENCİ PROJELERİ, ONAY VE MEDYA YÜKLEME -->
      <div v-else class="space-y-4">
        <div v-if="classProjects.length === 0" class="bg-white rounded-2xl p-6 border-2 border-slate-900 text-center text-xs font-bold text-slate-600">
          Henüz bu sınıfta kayıtlı öğrenci projesi bulunmuyor.
        </div>

        <div
          v-for="proj in classProjects"
          :key="proj.id"
          class="bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-3"
        >
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div class="flex items-center gap-2 flex-wrap">
                <h3 class="text-base font-black text-slate-900">{{ proj.project.proje_adi }}</h3>
                <span
                  :class="[
                    'px-2.5 py-0.5 rounded-full border border-slate-900 text-[10px] font-black',
                    proj.status === 'approved'
                      ? 'bg-[#4ade80] text-slate-950'
                      : proj.status === 'submitted'
                        ? 'bg-[#fde047] text-slate-950'
                        : 'bg-slate-100 text-slate-700'
                  ]"
                >
                  {{ proj.status === 'approved' ? '✅ Öğretmen Onaylı' : proj.status === 'submitted' ? '📤 Onay Bekliyor' : '📝 Taslak' }}
                </span>
              </div>
              <p class="text-xs font-bold text-slate-600 mt-0.5">
                Öğrenci: <strong>{{ proj.owner_student_name || proj.owner_student_id }}</strong> • İstek: "{{ proj.prompt }}"
              </p>
            </div>
          </div>

          <details class="rounded-2xl bg-slate-900 text-emerald-300 p-3 border-2 border-slate-900 text-xs">
            <summary class="font-black cursor-pointer text-white">💻 Arduino C++ Kodunu ve Parçaları İncele (Salt Okunur)</summary>
            <pre class="mt-2 overflow-x-auto font-mono text-[11px] whitespace-pre-wrap">{{ proj.project.arduino_kodu }}</pre>
          </details>

          <!-- Öğretmen Notu & Onay -->
          <div class="flex flex-col sm:flex-row gap-2">
            <input
              v-model="teacherNotes[proj.id]"
              type="text"
              placeholder="Öğrenciye ve veliye cesaretlendirici bir öğretmen notu yazın..."
              class="flex-1 px-3.5 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold bg-slate-50"
            />
            <button
              type="button"
              @click="handleApproveProject(proj.id)"
              class="px-4 py-2 rounded-xl bg-[#4ade80] hover:bg-emerald-400 border-2 border-slate-900 shadow-[0_3px_0_#15803d] font-black text-xs cursor-pointer shrink-0"
            >
              ✅ Öğretmen Onaylı İşaretle
            </button>
          </div>

          <!-- Medya Yükleme (Yalnız Veli Rızası Varsa!) -->
          <div class="p-3 rounded-2xl bg-sky-50 border-2 border-slate-900 space-y-2">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <span class="text-xs font-black text-slate-900">📸 Atölye Fotoğrafı / Videosu (JPG, PNG, MP4, WebM)</span>
              <template v-if="proj.owner_student_id && studentConsentLookup[proj.owner_student_id]">
                <div class="flex flex-wrap items-center gap-2">
                  <input
                    v-model="mediaCaption[proj.id]"
                    type="text"
                    placeholder="Kısa açıklama (opsiyonel)"
                    class="px-2.5 py-1.5 rounded-lg border border-slate-900 text-xs font-bold bg-white"
                  />
                  <label class="px-3 py-1.5 rounded-xl bg-[#fde047] hover:bg-[#fbbf24] border-2 border-slate-900 font-black text-xs cursor-pointer">
                    {{ uploadingProjectId === proj.id ? 'Yükleniyor...' : '📤 Foto/Video Seç' }}
                    <input
                      type="file"
                      accept="image/jpeg,image/png,video/mp4,video/webm"
                      class="hidden"
                      @change="handleMediaUpload(proj.id, $event)"
                    />
                  </label>
                </div>
              </template>
              <span v-else class="px-2.5 py-1 rounded-lg bg-amber-100 border border-slate-900 text-[11px] font-black text-amber-950">
                🔒 Veli açık rızası olmadığı için medya yükleme kapalıdır (KVKK)
              </span>
            </div>

            <!-- Yüklü Medyalar -->
            <div v-if="mediaByProject[proj.id]?.length" class="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-2">
              <div
                v-for="m in mediaByProject[proj.id]"
                :key="m.id"
                class="p-2 rounded-xl bg-white border border-slate-900 space-y-1"
              >
                <img
                  v-if="m.mime_type.startsWith('image/')"
                  :src="m.stream_url"
                  :alt="m.caption || 'Proje fotoğrafı'"
                  class="w-full h-36 object-cover rounded-lg border border-slate-900"
                />
                <video
                  v-else
                  :src="m.stream_url"
                  controls
                  class="w-full h-36 rounded-lg border border-slate-900 bg-black"
                ></video>
                <div v-if="m.caption" class="text-[11px] font-bold text-slate-700">{{ m.caption }}</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </main>

    <!-- PIN Sıfırlama Sonuç Modalı -->
    <div
      v-if="resetPinResult"
      class="fixed inset-0 z-50 bg-slate-900/75 flex items-center justify-center p-4"
      @click.self="resetPinResult = null"
    >
      <div class="bg-white rounded-[32px] border-[3px] border-slate-900 shadow-[0_12px_0_#0f172a] max-w-sm w-full max-h-[88vh] overflow-y-auto p-6 text-center space-y-3">
        <div class="text-4xl">🔑</div>
        <h3 class="text-lg font-black text-slate-900">{{ resetPinResult.name }} İçin Yeni PIN</h3>
        <div class="py-3 px-4 rounded-2xl bg-[#fef08a] border-2 border-slate-900 text-3xl font-black tracking-widest">
          {{ resetPinResult.pin }}
        </div>
        <p class="text-xs font-bold text-slate-600">
          Bu PIN kodunu öğrencinize söyleyebilirsiniz. Güvenlik nedeniyle sistemde yalnızca şifrelenmiş (Argon2) özeti saklanır.
        </p>
        <button
          type="button"
          @click="resetPinResult = null"
          class="w-full py-2.5 rounded-2xl bg-[#4ade80] border-2 border-slate-900 font-black text-sm cursor-pointer"
        >
          Tamam 👍
        </button>
      </div>
    </div>
  </div>
</template>
