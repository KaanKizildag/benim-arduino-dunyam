<script setup lang="ts">
import { ref } from 'vue';
import { api } from '../api/client';
import type { AuthUser, ClassRosterResponse, ClassRosterStudent } from '../types/auth';

const emit = defineEmits<{
  (e: 'authenticated', user: AuthUser): void;
}>();

const activeTab = ref<'student' | 'adult'>('student');
const studentMode = ref<'school' | 'individual'>('school');
const individualStudentSubMode = ref<'login' | 'register'>('login');
const adultSubMode = ref<'login' | 'register_parent'>('login');

const KID_AVATARS = ['🧑‍🚀', '🤖', '🦊', '🐱', '🦄', '🦖', '🚀', '⚡', '🧠', '🦉'];

// Kurumsal Öğrenci Giriş Akışı: 1) Sınıf kodu -> 2) Avatar/İsim seç -> 3) PIN gir
const joinCode = ref('');
const roster = ref<ClassRosterResponse | null>(null);
const selectedStudent = ref<ClassRosterStudent | null>(null);
const studentPin = ref('');
const studentError = ref('');
const isLoadingRoster = ref(false);
const isLoggingInStudent = ref(false);

// Bireysel Öğrenci Giriş & Kayıt Akışı (E-postasız, KVKK uyumlu)
const indUsername = ref('');
const indPin = ref('');
const indDisplayName = ref('');
const indAvatar = ref('🧑‍🚀');
const indStudentError = ref('');
const isSubmittingIndStudent = ref(false);

// Yetişkin Giriş & Bireysel Veli Kayıt Akışı
const identifier = ref('');
const password = ref('');
const showPassword = ref(false);
const adultError = ref('');
const isLoggingInAdult = ref(false);

const regParentName = ref('');
const regParentEmail = ref('');
const regParentPassword = ref('');
const regParentPasswordConfirm = ref('');
const isRegisteringParent = ref(false);

async function handleLookupClass() {
  studentError.value = '';
  if (!joinCode.value.trim()) {
    studentError.value = 'Lütfen öğretmeninin verdiği sınıf kodunu yaz! 🏫';
    return;
  }
  isLoadingRoster.value = true;
  try {
    roster.value = await api.getClassRoster(joinCode.value);
    selectedStudent.value = null;
    studentPin.value = '';
  } catch (err: any) {
    studentError.value = err?.message || 'Sınıf kodu bulunamadı.';
    roster.value = null;
  } finally {
    isLoadingRoster.value = false;
  }
}

function appendPinDigit(d: string, target: 'school' | 'individual' = 'school') {
  if (target === 'individual') {
    if (indPin.value.length < 6) indPin.value += d;
  } else {
    if (studentPin.value.length < 6) studentPin.value += d;
  }
}

function backspacePin(target: 'school' | 'individual' = 'school') {
  if (target === 'individual') {
    indPin.value = indPin.value.slice(0, -1);
  } else {
    studentPin.value = studentPin.value.slice(0, -1);
  }
}

async function handleStudentLogin() {
  studentError.value = '';
  if (!roster.value || !selectedStudent.value) {
    studentError.value = 'Lütfen önce kendi ismini ve avatarını seç! 🧑‍🚀';
    return;
  }
  if (studentPin.value.length < 4) {
    studentError.value = 'PIN kodun en az 4 rakamdan oluşmalı! 🔢';
    return;
  }
  isLoggingInStudent.value = true;
  try {
    const res = await api.loginStudent({
      join_code: joinCode.value.trim().toUpperCase(),
      student_id: selectedStudent.value.id,
      pin: studentPin.value,
    });
    emit('authenticated', res.user);
  } catch (err: any) {
    studentError.value = err?.message || 'Giriş yapılamadı.';
    studentPin.value = '';
  } finally {
    isLoggingInStudent.value = false;
  }
}

async function handleIndividualStudentLogin() {
  indStudentError.value = '';
  if (!indUsername.value.trim()) {
    indStudentError.value = 'Lütfen mucit kullanıcı adını yaz! 🧑‍🚀';
    return;
  }
  if (indPin.value.length < 4) {
    indStudentError.value = 'PIN kodun en az 4 rakamdan oluşmalı! 🔢';
    return;
  }
  isSubmittingIndStudent.value = true;
  try {
    const res = await api.loginIndividualStudent({
      username: indUsername.value.trim(),
      pin: indPin.value,
    });
    emit('authenticated', res.user);
  } catch (err: any) {
    indStudentError.value = err?.message || 'Giriş yapılamadı.';
    indPin.value = '';
  } finally {
    isSubmittingIndStudent.value = false;
  }
}

async function handleIndividualStudentRegister() {
  indStudentError.value = '';
  if (!indDisplayName.value.trim()) {
    indStudentError.value = 'Lütfen adını veya mucit takma adını yaz! 🌟';
    return;
  }
  if (indUsername.value.trim().length < 3) {
    indStudentError.value = 'Kullanıcı adın en az 3 karakter olmalı (örnek: efe_mucit).';
    return;
  }
  if (!/^\d{4,6}$/.test(indPin.value)) {
    indStudentError.value = 'PIN kodun 4 ile 6 haneli sadece rakamlardan oluşmalı! 🔢';
    return;
  }
  isSubmittingIndStudent.value = true;
  try {
    const res = await api.registerIndividualStudent({
      display_name: indDisplayName.value.trim(),
      username: indUsername.value.trim(),
      pin: indPin.value,
      avatar: indAvatar.value,
    });
    emit('authenticated', res.user);
  } catch (err: any) {
    indStudentError.value = err?.message || 'Hesap oluşturulamadı.';
  } finally {
    isSubmittingIndStudent.value = false;
  }
}

async function handleAdultLogin() {
  adultError.value = '';
  if (!identifier.value.trim() || !password.value) {
    adultError.value = 'Lütfen kullanıcı adı/e-posta ve parolanızı girin.';
    return;
  }
  isLoggingInAdult.value = true;
  try {
    const res = await api.loginAdult(identifier.value.trim(), password.value);
    emit('authenticated', res.user);
  } catch (err: any) {
    adultError.value = err?.message || 'Giriş başarısız oldu.';
  } finally {
    isLoggingInAdult.value = false;
  }
}

async function handleParentRegister() {
  adultError.value = '';
  if (!regParentName.value.trim() || !regParentEmail.value.trim()) {
    adultError.value = 'Lütfen ad soyad ve e-posta adresinizi girin.';
    return;
  }
  if (regParentPassword.value.length < 8) {
    adultError.value = 'Parolanız en az 8 karakter olmalıdır.';
    return;
  }
  if (regParentPassword.value !== regParentPasswordConfirm.value) {
    adultError.value = 'Girdiğiniz parolalar eşleşmiyor.';
    return;
  }
  isRegisteringParent.value = true;
  try {
    const res = await api.registerIndividualParent({
      display_name: regParentName.value.trim(),
      email: regParentEmail.value.trim(),
      password: regParentPassword.value,
    });
    emit('authenticated', res.user);
  } catch (err: any) {
    adultError.value = err?.message || 'Veli hesabı oluşturulamadı.';
  } finally {
    isRegisteringParent.value = false;
  }
}
</script>

<template>
  <div class="min-h-screen doodle-bg flex flex-col items-center justify-center p-4 select-none">
    <div class="w-full max-w-xl bg-white rounded-[32px] border-[3px] border-slate-900 shadow-[0_10px_0_#0f172a] overflow-hidden flex flex-col max-h-[92vh]">

      <!-- Üst Marka Başlığı -->
      <div class="bg-[#7dd3fc] px-6 py-4 border-b-[3px] border-slate-900 flex items-center justify-between shrink-0">
        <div class="flex items-center gap-3">
          <div class="w-12 h-12 rounded-2xl bg-[#fef08a] border-2 border-slate-900 shadow-[0_3px_0_#0f172a] flex items-center justify-center text-2xl">
            🤖
          </div>
          <div>
            <h1 class="text-xl sm:text-2xl font-black text-slate-900 leading-tight">
              Benim Arduino Dünyam
            </h1>
            <p class="text-xs font-extrabold text-slate-700">
              Güvenli Okul & Bireysel Atölye Girişi 🚀
            </p>
          </div>
        </div>
        <span class="px-3 py-1 rounded-full bg-white border-2 border-slate-900 text-xs font-black text-teal-800 shadow-[0_2px_0_#0f172a]">
          8–14 Yaş
        </span>
      </div>

      <!-- Sekme Seçici: Öğrenciyim vs Öğretmen/Veli/Yönetici -->
      <div class="grid grid-cols-2 gap-2 p-3 bg-slate-100 border-b-2 border-slate-900 shrink-0">
        <button
          type="button"
          @click="activeTab = 'student'"
          :class="[
            'py-2.5 px-3 rounded-2xl border-2 border-slate-900 font-black text-xs sm:text-sm transition-all cursor-pointer flex items-center justify-center gap-2',
            activeTab === 'student'
              ? 'bg-[#fde047] text-slate-950 shadow-[0_4px_0_#ca8a04]'
              : 'bg-white text-slate-700 hover:bg-slate-50 shadow-[0_2px_0_#0f172a]'
          ]"
        >
          <span class="text-lg">🧑‍🚀</span>
          <span>Öğrenciyim</span>
        </button>

        <button
          type="button"
          @click="activeTab = 'adult'"
          :class="[
            'py-2.5 px-3 rounded-2xl border-2 border-slate-900 font-black text-xs sm:text-sm transition-all cursor-pointer flex items-center justify-center gap-2',
            activeTab === 'adult'
              ? 'bg-[#4ade80] text-slate-950 shadow-[0_4px_0_#15803d]'
              : 'bg-white text-slate-700 hover:bg-slate-50 shadow-[0_2px_0_#0f172a]'
          ]"
        >
          <span class="text-lg">👩‍🏫</span>
          <span>Veli / Öğretmen / Yönetici</span>
        </button>
      </div>

      <!-- İçerik Gövdesi -->
      <div class="p-5 sm:p-6 overflow-y-auto flex-1 space-y-4">

        <!-- ================= SEKME 1: ÖĞRENCİYİM ================= -->
        <template v-if="activeTab === 'student'">
          <!-- Alt Mod Seçici: Okul vs Bireysel/Ev -->
          <div class="grid grid-cols-2 gap-2 p-1.5 rounded-2xl bg-sky-50 border-2 border-slate-900">
            <button
              type="button"
              @click="studentMode = 'school'; indStudentError = ''"
              :class="[
                'py-2 px-3 rounded-xl font-black text-xs transition cursor-pointer flex items-center justify-center gap-1.5',
                studentMode === 'school'
                  ? 'bg-white border-2 border-slate-900 shadow-[0_2px_0_#0f172a] text-slate-950'
                  : 'text-slate-600 hover:text-slate-900'
              ]"
            >
              <span>🏫</span>
              <span>Okul / Sınıf Kodu</span>
            </button>
            <button
              type="button"
              @click="studentMode = 'individual'; studentError = ''"
              :class="[
                'py-2 px-3 rounded-xl font-black text-xs transition cursor-pointer flex items-center justify-center gap-1.5',
                studentMode === 'individual'
                  ? 'bg-[#fef08a] border-2 border-slate-900 shadow-[0_2px_0_#0f172a] text-slate-950'
                  : 'text-slate-600 hover:text-slate-900'
              ]"
            >
              <span>🏠</span>
              <span>Bireysel / Ev Girişi</span>
            </button>
          </div>

          <!-- ===== 1A: KURUMSAL OKUL ÖĞRENCİSİ ===== -->
          <template v-if="studentMode === 'school'">
            <div
              v-if="studentError"
              class="p-3.5 rounded-2xl bg-amber-100 border-2 border-slate-900 text-xs font-extrabold text-slate-900 flex items-start gap-2 shadow-[0_3px_0_#ca8a04]"
            >
              <span class="text-lg shrink-0">💡</span>
              <span>{{ studentError }}</span>
            </div>

            <!-- Adım 1: Sınıf Kodu -->
            <div v-if="!roster" class="space-y-3">
              <div class="p-4 rounded-2xl bg-[#f0f9ff] border-2 border-slate-900 space-y-2">
                <label class="block text-sm font-black text-slate-900">
                  1️⃣ Öğretmeninin Verdiği Sınıf Kodu Nedir? 🏫
                </label>
                <p class="text-xs font-bold text-slate-600">
                  Tahtada yazan 6 harf/rakamlı sınıf kodunu gir ve kendi avatarını seç!
                </p>
                <form @submit.prevent="handleLookupClass" class="flex flex-col sm:flex-row gap-2 pt-1">
                  <input
                    v-model="joinCode"
                    type="text"
                    maxlength="12"
                    placeholder="Örn: ROBO5A"
                    class="flex-1 px-4 py-3 rounded-2xl border-2 border-slate-900 text-lg font-black uppercase tracking-widest text-center bg-white outline-none focus:ring-2 focus:ring-sky-400"
                  />
                  <button
                    type="submit"
                    :disabled="isLoadingRoster"
                    class="px-6 py-3 rounded-2xl bg-[#fde047] hover:bg-[#fbbf24] border-2 border-slate-900 shadow-[0_4px_0_#0f172a] active:translate-y-0.5 active:shadow-none font-black text-sm text-slate-950 cursor-pointer transition"
                  >
                    {{ isLoadingRoster ? 'Aranıyor...' : 'Sınıfımı Bul 🚀' }}
                  </button>
                </form>
              </div>
            </div>

            <!-- Adım 2: Avatar / İsim Seçimi -->
            <div v-else-if="!selectedStudent" class="space-y-3">
              <div class="flex items-center justify-between bg-emerald-100 px-4 py-2.5 rounded-2xl border-2 border-slate-900">
                <div>
                  <div class="text-xs font-bold text-emerald-900">{{ roster.institution_name }}</div>
                  <div class="text-sm font-black text-slate-900">🏫 {{ roster.class_name }}</div>
                </div>
                <button
                  type="button"
                  @click="roster = null; joinCode = ''"
                  class="px-3 py-1 rounded-xl bg-white border-2 border-slate-900 text-xs font-black cursor-pointer"
                >
                  Kodu Değiştir
                </button>
              </div>

              <h3 class="text-sm font-black text-slate-900">
                2️⃣ Listeden Kendi İsmini ve Avatarını Seç! ✨
              </h3>

              <div v-if="roster.students.length === 0" class="p-4 rounded-2xl bg-amber-50 border-2 border-slate-900 text-xs font-bold">
                Bu sınıfa henüz öğrenci eklenmemiş. Öğretmenine haber verebilirsin! 😊
              </div>

              <div class="grid grid-cols-2 sm:grid-cols-3 gap-2.5 max-h-60 overflow-y-auto p-1">
                <button
                  v-for="stu in roster.students"
                  :key="stu.id"
                  type="button"
                  @click="selectedStudent = stu; studentError = ''"
                  class="p-3 rounded-2xl bg-white hover:bg-[#fef08a] border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none flex flex-col items-center gap-1.5 cursor-pointer transition"
                >
                  <span class="text-3xl">{{ stu.avatar || '🧑‍🚀' }}</span>
                  <span class="text-xs font-black text-slate-900 truncate w-full text-center">{{ stu.display_name }}</span>
                </button>
              </div>
            </div>

            <!-- Adım 3: 4-6 Haneli PIN Girişi -->
            <div v-else class="space-y-3">
              <div class="flex items-center justify-between bg-[#fef08a] px-4 py-2.5 rounded-2xl border-2 border-slate-900">
                <div class="flex items-center gap-2.5">
                  <span class="text-3xl">{{ selectedStudent.avatar || '🧑‍🚀' }}</span>
                  <div>
                    <div class="text-xs font-bold text-slate-700">Merhaba Genç Mucit!</div>
                    <div class="text-base font-black text-slate-900">{{ selectedStudent.display_name }}</div>
                  </div>
                </div>
                <button
                  type="button"
                  @click="selectedStudent = null; studentPin = ''"
                  class="px-3 py-1 rounded-xl bg-white border-2 border-slate-900 text-xs font-black cursor-pointer"
                >
                  Ben Değilim ↩
                </button>
              </div>

              <form @submit.prevent="handleStudentLogin" class="space-y-3">
                <label class="block text-sm font-black text-slate-900 text-center">
                  3️⃣ Gizli PIN Kodunu Tuşla (4–6 Rakam) 🔑
                </label>

                <input
                  v-model="studentPin"
                  type="password"
                  inputmode="numeric"
                  maxlength="6"
                  placeholder="••••"
                  class="w-full py-3 px-4 rounded-2xl border-2 border-slate-900 text-2xl font-black tracking-[0.5em] text-center bg-slate-50 outline-none focus:ring-2 focus:ring-sky-400"
                />

                <!-- Eğlenceli Dokunmatik Rakam Tuş Takımı -->
                <div class="grid grid-cols-3 gap-2 max-w-xs mx-auto">
                  <button
                    v-for="n in ['1','2','3','4','5','6','7','8','9']"
                    :key="n"
                    type="button"
                    @click="appendPinDigit(n, 'school')"
                    class="py-2.5 rounded-xl bg-white hover:bg-sky-100 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none font-black text-base cursor-pointer"
                  >
                    {{ n }}
                  </button>
                  <button
                    type="button"
                    @click="studentPin = ''"
                    class="py-2.5 rounded-xl bg-rose-100 hover:bg-rose-200 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none font-black text-xs cursor-pointer"
                  >
                    Temizle
                  </button>
                  <button
                    type="button"
                    @click="appendPinDigit('0', 'school')"
                    class="py-2.5 rounded-xl bg-white hover:bg-sky-100 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none font-black text-base cursor-pointer"
                  >
                    0
                  </button>
                  <button
                    type="button"
                    @click="backspacePin('school')"
                    class="py-2.5 rounded-xl bg-amber-100 hover:bg-amber-200 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none font-black text-sm cursor-pointer"
                  >
                    ⌫
                  </button>
                </div>

                <button
                  type="submit"
                  :disabled="isLoggingInStudent"
                  class="w-full py-3.5 rounded-2xl bg-[#4ade80] hover:bg-emerald-400 border-2 border-slate-900 shadow-[0_4px_0_#15803d] active:translate-y-0.5 active:shadow-none font-black text-sm text-slate-950 cursor-pointer transition"
                >
                  {{ isLoggingInStudent ? 'Atölye Açılıyor...' : 'Atölyeye Başla! 🚀' }}
                </button>
              </form>
            </div>
          </template>

          <!-- ===== 1B: BİREYSEL / EV ÖĞRENCİSİ ===== -->
          <template v-else>
            <div
              v-if="indStudentError"
              class="p-3.5 rounded-2xl bg-amber-100 border-2 border-slate-900 text-xs font-extrabold text-slate-900 flex items-start gap-2 shadow-[0_3px_0_#ca8a04]"
            >
              <span class="text-lg shrink-0">💡</span>
              <span>{{ indStudentError }}</span>
            </div>

            <!-- Bireysel Giriş -->
            <form
              v-if="individualStudentSubMode === 'login'"
              @submit.prevent="handleIndividualStudentLogin"
              class="space-y-3"
            >
              <div class="p-3.5 rounded-2xl bg-[#fefce8] border-2 border-slate-900 space-y-2.5">
                <div class="text-xs font-black text-slate-800">
                  🏠 Evde Kendi Hesabınla Giriş Yap (Okul Kodu Gerekmez!)
                </div>
                <div>
                  <label class="block text-xs font-black text-slate-800 mb-1">Mucit Kullanıcı Adın</label>
                  <input
                    v-model="indUsername"
                    type="text"
                    autocomplete="username"
                    placeholder="Örn: efe_mucit"
                    class="w-full px-4 py-2.5 rounded-2xl border-2 border-slate-900 text-sm font-black bg-white outline-none focus:ring-2 focus:ring-sky-400"
                  />
                </div>
                <div>
                  <label class="block text-xs font-black text-slate-800 mb-1">Gizli PIN Kodun (4–6 Rakam)</label>
                  <input
                    v-model="indPin"
                    type="password"
                    inputmode="numeric"
                    maxlength="6"
                    placeholder="••••"
                    class="w-full py-2.5 px-4 rounded-2xl border-2 border-slate-900 text-xl font-black tracking-[0.5em] text-center bg-white outline-none focus:ring-2 focus:ring-sky-400"
                  />
                </div>
                <div class="grid grid-cols-3 gap-1.5 max-w-[260px] mx-auto pt-1">
                  <button
                    v-for="n in ['1','2','3','4','5','6','7','8','9']"
                    :key="n"
                    type="button"
                    @click="appendPinDigit(n, 'individual')"
                    class="py-2 rounded-xl bg-white hover:bg-sky-100 border-2 border-slate-900 shadow-[0_2px_0_#0f172a] active:translate-y-0.5 active:shadow-none font-black text-sm cursor-pointer"
                  >
                    {{ n }}
                  </button>
                  <button
                    type="button"
                    @click="indPin = ''"
                    class="py-2 rounded-xl bg-rose-100 hover:bg-rose-200 border-2 border-slate-900 shadow-[0_2px_0_#0f172a] active:translate-y-0.5 active:shadow-none font-black text-[11px] cursor-pointer"
                  >
                    Temizle
                  </button>
                  <button
                    type="button"
                    @click="appendPinDigit('0', 'individual')"
                    class="py-2 rounded-xl bg-white hover:bg-sky-100 border-2 border-slate-900 shadow-[0_2px_0_#0f172a] active:translate-y-0.5 active:shadow-none font-black text-sm cursor-pointer"
                  >
                    0
                  </button>
                  <button
                    type="button"
                    @click="backspacePin('individual')"
                    class="py-2 rounded-xl bg-amber-100 hover:bg-amber-200 border-2 border-slate-900 shadow-[0_2px_0_#0f172a] active:translate-y-0.5 active:shadow-none font-black text-xs cursor-pointer"
                  >
                    ⌫
                  </button>
                </div>
              </div>

              <button
                type="submit"
                :disabled="isSubmittingIndStudent"
                class="w-full py-3.5 rounded-2xl bg-[#4ade80] hover:bg-emerald-400 border-2 border-slate-900 shadow-[0_4px_0_#15803d] active:translate-y-0.5 active:shadow-none font-black text-sm text-slate-950 cursor-pointer transition"
              >
                {{ isSubmittingIndStudent ? 'Atölye Açılıyor...' : 'Bireysel Atölyeme Gir! 🚀' }}
              </button>

              <div class="text-center pt-1">
                <button
                  type="button"
                  @click="individualStudentSubMode = 'register'; indStudentError = ''; indPin = ''"
                  class="text-xs font-black text-sky-700 hover:text-sky-900 underline cursor-pointer"
                >
                  ✨ Hesabın yok mu? Hemen Ücretsiz Mucit Hesabı Oluştur!
                </button>
              </div>
            </form>

            <!-- Bireysel Öğrenci Kaydı (E-postasız, KVKK uyumlu) -->
            <form
              v-else
              @submit.prevent="handleIndividualStudentRegister"
              class="space-y-3"
            >
              <div class="p-3 rounded-2xl bg-emerald-50 border-2 border-emerald-400 text-[11px] font-extrabold text-emerald-950">
                🛡️ KVKK Güvencesi: Çocuklardan e-posta veya telefon istemiyoruz! İstediğin zaman içerideki kodla velini bağlayabilirsin.
              </div>

              <div>
                <label class="block text-xs font-black text-slate-800 mb-1">Avatarını Seç</label>
                <div class="flex flex-wrap gap-1.5">
                  <button
                    v-for="av in KID_AVATARS"
                    :key="av"
                    type="button"
                    @click="indAvatar = av"
                    :class="[
                      'w-10 h-10 rounded-xl border-2 border-slate-900 text-xl flex items-center justify-center cursor-pointer transition',
                      indAvatar === av ? 'bg-[#fde047] shadow-[0_2px_0_#ca8a04] scale-105' : 'bg-white hover:bg-slate-100'
                    ]"
                  >
                    {{ av }}
                  </button>
                </div>
              </div>

              <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <div>
                  <label class="block text-xs font-black text-slate-800 mb-1">Adın / Takma Adın</label>
                  <input
                    v-model="indDisplayName"
                    type="text"
                    required
                    placeholder="Örn: Efe"
                    class="w-full px-3.5 py-2.5 rounded-2xl border-2 border-slate-900 text-sm font-bold bg-slate-50 outline-none focus:ring-2 focus:ring-sky-400"
                  />
                </div>
                <div>
                  <label class="block text-xs font-black text-slate-800 mb-1">Kullanıcı Adın (İngilizce harf/rakam)</label>
                  <input
                    v-model="indUsername"
                    type="text"
                    required
                    placeholder="Örn: efe_mucit"
                    class="w-full px-3.5 py-2.5 rounded-2xl border-2 border-slate-900 text-sm font-bold bg-slate-50 outline-none focus:ring-2 focus:ring-sky-400"
                  />
                </div>
              </div>

              <div>
                <label class="block text-xs font-black text-slate-800 mb-1">Gizli PIN Kodun (4–6 Rakam)</label>
                <input
                  v-model="indPin"
                  type="password"
                  inputmode="numeric"
                  maxlength="6"
                  required
                  placeholder="Örn: 2580"
                  class="w-full px-4 py-2.5 rounded-2xl border-2 border-slate-900 text-lg font-black tracking-[0.4em] text-center bg-slate-50 outline-none focus:ring-2 focus:ring-sky-400"
                />
              </div>

              <button
                type="submit"
                :disabled="isSubmittingIndStudent"
                class="w-full py-3.5 rounded-2xl bg-[#fde047] hover:bg-[#facc15] border-2 border-slate-900 shadow-[0_4px_0_#ca8a04] active:translate-y-0.5 active:shadow-none font-black text-sm text-slate-950 cursor-pointer transition"
              >
                {{ isSubmittingIndStudent ? 'Hesap Oluşturuluyor...' : 'Mucit Hesabımı Aç ve Başla! 🚀' }}
              </button>

              <div class="text-center">
                <button
                  type="button"
                  @click="individualStudentSubMode = 'login'; indStudentError = ''"
                  class="text-xs font-black text-slate-700 hover:text-slate-950 underline cursor-pointer"
                >
                  ↩ Zaten bireysel hesabım var, giriş yap
                </button>
              </div>
            </form>
          </template>
        </template>

        <!-- ================= SEKME 2: YETİŞKİN GİRİŞİ & BİREYSEL VELİ KAYDI ================= -->
        <template v-else>
          <div class="grid grid-cols-2 gap-2 p-1.5 rounded-2xl bg-emerald-50 border-2 border-slate-900">
            <button
              type="button"
              @click="adultSubMode = 'login'; adultError = ''"
              :class="[
                'py-2 px-3 rounded-xl font-black text-xs transition cursor-pointer',
                adultSubMode === 'login'
                  ? 'bg-white border-2 border-slate-900 shadow-[0_2px_0_#0f172a] text-slate-950'
                  : 'text-slate-600 hover:text-slate-900'
              ]"
            >
              🔐 Mevcut Hesapla Giriş
            </button>
            <button
              type="button"
              @click="adultSubMode = 'register_parent'; adultError = ''"
              :class="[
                'py-2 px-3 rounded-xl font-black text-xs transition cursor-pointer',
                adultSubMode === 'register_parent'
                  ? 'bg-[#4ade80] border-2 border-slate-900 shadow-[0_2px_0_#15803d] text-slate-950'
                  : 'text-slate-600 hover:text-slate-900'
              ]"
            >
              👪 Bireysel Veli Kaydı
            </button>
          </div>

          <div
            v-if="adultError"
            class="p-3.5 rounded-2xl bg-rose-100 border-2 border-slate-900 text-xs font-extrabold text-rose-950 flex items-center gap-2"
          >
            <span>⚠️</span>
            <span>{{ adultError }}</span>
          </div>

          <!-- Yetişkin Giriş Formu -->
          <form v-if="adultSubMode === 'login'" @submit.prevent="handleAdultLogin" class="space-y-3.5">
            <div>
              <label class="block text-xs font-black text-slate-800 mb-1">
                Kullanıcı Adı veya E-posta
              </label>
              <input
                v-model="identifier"
                type="text"
                autocomplete="username"
                placeholder="Örn: veli@ornek.com veya ogretmen_ayse"
                class="w-full px-4 py-2.5 rounded-2xl border-2 border-slate-900 text-sm font-bold bg-slate-50 outline-none focus:ring-2 focus:ring-sky-400"
              />
            </div>

            <div>
              <label class="block text-xs font-black text-slate-800 mb-1">
                Parola
              </label>
              <div class="relative">
                <input
                  v-model="password"
                  :type="showPassword ? 'text' : 'password'"
                  autocomplete="current-password"
                  placeholder="••••••••"
                  class="w-full px-4 py-2.5 pr-12 rounded-2xl border-2 border-slate-900 text-sm font-bold bg-slate-50 outline-none focus:ring-2 focus:ring-sky-400"
                />
                <button
                  type="button"
                  @click="showPassword = !showPassword"
                  class="absolute right-3 top-2.5 text-sm cursor-pointer"
                >
                  {{ showPassword ? '🙈' : '👁️' }}
                </button>
              </div>
            </div>

            <button
              type="submit"
              :disabled="isLoggingInAdult"
              class="w-full py-3.5 rounded-2xl bg-[#38bdf8] hover:bg-[#0ea5e9] border-2 border-slate-900 shadow-[0_4px_0_#0f172a] active:translate-y-0.5 active:shadow-none font-black text-sm text-slate-950 cursor-pointer transition"
            >
              {{ isLoggingInAdult ? 'Giriş Yapılıyor...' : 'Güvenli Giriş Yap 🔐' }}
            </button>
          </form>

          <!-- Bireysel Veli Kayıt Formu -->
          <form v-else @submit.prevent="handleParentRegister" class="space-y-3">
            <div class="p-3 rounded-2xl bg-sky-50 border-2 border-sky-300 text-[11px] font-bold text-slate-800">
              👪 Kuruma bağlı olmadan bireysel veli hesabı açın; çocuğunuz için profil oluşturun veya çocuğunuzun eşleştirme koduyla projelerini takip edin.
            </div>

            <div>
              <label class="block text-xs font-black text-slate-800 mb-1">Ad Soyad</label>
              <input
                v-model="regParentName"
                type="text"
                required
                placeholder="Örn: Zeynep Kaya"
                class="w-full px-4 py-2.5 rounded-2xl border-2 border-slate-900 text-sm font-bold bg-slate-50 outline-none focus:ring-2 focus:ring-sky-400"
              />
            </div>

            <div>
              <label class="block text-xs font-black text-slate-800 mb-1">E-posta Adresi</label>
              <input
                v-model="regParentEmail"
                type="email"
                required
                autocomplete="email"
                placeholder="zeynep@ornek.com"
                class="w-full px-4 py-2.5 rounded-2xl border-2 border-slate-900 text-sm font-bold bg-slate-50 outline-none focus:ring-2 focus:ring-sky-400"
              />
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div>
                <label class="block text-xs font-black text-slate-800 mb-1">Parola (En az 8 karakter)</label>
                <input
                  v-model="regParentPassword"
                  type="password"
                  required
                  minlength="8"
                  autocomplete="new-password"
                  placeholder="••••••••"
                  class="w-full px-4 py-2.5 rounded-2xl border-2 border-slate-900 text-sm font-bold bg-slate-50 outline-none focus:ring-2 focus:ring-sky-400"
                />
              </div>
              <div>
                <label class="block text-xs font-black text-slate-800 mb-1">Parola Tekrar</label>
                <input
                  v-model="regParentPasswordConfirm"
                  type="password"
                  required
                  minlength="8"
                  autocomplete="new-password"
                  placeholder="••••••••"
                  class="w-full px-4 py-2.5 rounded-2xl border-2 border-slate-900 text-sm font-bold bg-slate-50 outline-none focus:ring-2 focus:ring-sky-400"
                />
              </div>
            </div>

            <button
              type="submit"
              :disabled="isRegisteringParent"
              class="w-full py-3.5 rounded-2xl bg-[#4ade80] hover:bg-emerald-400 border-2 border-slate-900 shadow-[0_4px_0_#15803d] active:translate-y-0.5 active:shadow-none font-black text-sm text-slate-950 cursor-pointer transition"
            >
              {{ isRegisteringParent ? 'Hesap Oluşturuluyor...' : 'Bireysel Veli Hesabımı Oluştur 👪' }}
            </button>
          </form>
        </template>

      </div>
    </div>
  </div>
</template>
