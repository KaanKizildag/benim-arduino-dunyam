<template>
  <header class="bg-[#7dd3fc] px-3 sm:px-6 py-2.5 sm:py-3 border-b-[3px] border-slate-900 select-none shrink-0 shadow-xs">
    <div class="w-full flex flex-wrap items-center justify-between gap-3">
      
      <!-- Sol: Logo + Oturum Açan Kullanıcı Avatar/İsim Kartı -->
      <div class="flex items-center gap-2.5">
        <div
          class="flex items-center gap-2 cursor-pointer group"
          @click="$emit('go-step', 1)"
          title="İlk Adıma Git"
        >
          <div class="w-10 h-10 rounded-2xl bg-[#0d9488] border-2 border-slate-900 shadow-[0_3px_0_#0f172a] flex items-center justify-center text-white text-base font-black group-hover:rotate-6 transition-transform">
            <svg class="w-6 h-6 fill-current" viewBox="0 0 24 24">
              <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 14H9v-2h2v2zm0-4H9V8h2v4zm4 4h-2v-2h2v2zm0-4h-2V8h2v4z"/>
            </svg>
          </div>

          <div class="flex flex-col">
            <div class="flex items-center gap-0.5 font-black text-lg sm:text-xl tracking-tight leading-none drop-shadow-[0_2px_0_rgba(255,255,255,0.8)]">
              <span class="text-amber-500">B</span>
              <span class="text-sky-600">e</span>
              <span class="text-emerald-500">n</span>
              <span class="text-purple-600">i</span>
              <span class="text-rose-500">m</span>
              <span class="text-slate-800 ml-1.5">Arduino</span>
              <span class="text-teal-700 ml-1.5">Dünyam</span>
            </div>
            <span class="text-[9px] font-black text-teal-900/80 tracking-widest uppercase mt-0.5">
              {{ institutionName || (isIndividualStudent ? 'Bireysel Mucit Atölyesi 🏠' : 'Çocuk AI Stüdyosu 🚀') }}
            </span>
          </div>
        </div>

        <!-- Kullanıcı Rozeti (Admin localStorage anahtarı kaldırıldı, gerçek oturum bilgisi) -->
        <div
          v-if="userDisplayName"
          class="px-2.5 py-1 rounded-2xl bg-white/90 border-2 border-slate-900 shadow-[0_2px_0_#0f172a] flex items-center gap-1.5 text-xs font-black text-slate-900"
        >
          <span class="text-base">{{ userAvatar || '🧑‍🚀' }}</span>
          <span class="max-w-[120px] truncate">{{ userDisplayName }}</span>
          <span
            v-if="remainingProjects !== undefined && remainingProjects !== null"
            class="px-1.5 py-0.2 rounded-full bg-[#fef08a] border border-slate-900 text-[10px] font-black"
            title="Bugün kalan yeni AI proje hakkın"
          >
            ⚡ {{ remainingProjects }} Hak
          </span>
        </div>
      </div>

      <!-- Orta: 4 Ayrı Ekran Sekmeleri -->
      <nav class="flex items-center gap-1 sm:gap-2 overflow-x-auto py-0.5 max-w-full">
        <button
          v-for="step in steps"
          :key="step.num"
          type="button"
          @click="$emit('go-step', step.num)"
          :class="[
            'px-2.5 sm:px-4 py-1.5 sm:py-2 rounded-2xl text-xs sm:text-sm font-black transition-all cursor-pointer whitespace-nowrap border-2 border-slate-900',
            currentStep === step.num
              ? 'bg-[#fbbf24] text-slate-900 shadow-[0_4px_0_#ca8a04] scale-103'
              : 'bg-white/70 text-slate-800 hover:bg-white shadow-[0_2px_0_#0f172a]'
          ]"
        >
          {{ step.num }}. {{ step.title }}
        </button>
      </nav>

      <!-- Sağ: Projelerim, Öğretmene Gönder, Fikirler, Çantam, Oto-Kayıt, (Yetişkinse Yönetim Paneli), Çıkış -->
      <div class="flex items-center gap-1.5 sm:gap-2 flex-wrap justify-end">
        <!-- Öğretmen / Müdür Stüdyo Önizlemesindeyse Panele Dön Butonu -->
        <button
          v-if="showBackToPanel"
          type="button"
          @click="$emit('back-to-panel')"
          class="px-3 py-1.5 sm:py-2 rounded-2xl bg-indigo-200 hover:bg-indigo-300 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none text-slate-950 text-xs font-black transition flex items-center gap-1.5 cursor-pointer"
        >
          <span>🏫</span>
          <span>Yönetim Paneli</span>
        </button>

        <!-- Bireysel Öğrenci İçin Velim / Eşleştirme Butonu -->
        <button
          v-if="isIndividualStudent"
          type="button"
          @click="$emit('open-parent-pairing')"
          class="px-2.5 sm:px-3 py-1.5 sm:py-2 rounded-2xl bg-pink-200 hover:bg-pink-300 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none text-slate-950 text-xs font-black transition flex items-center gap-1.5 cursor-pointer"
          title="Velini eşleştir ve gelen tebrik notlarını gör"
        >
          <span>👪</span>
          <span class="hidden md:inline">Velim</span>
          <span
            v-if="unreadNotificationsCount && unreadNotificationsCount > 0"
            class="px-1.5 py-0.2 rounded-full bg-rose-500 text-white text-[10px] font-black border border-slate-900"
          >
            {{ unreadNotificationsCount }}
          </span>
        </button>

        <!-- Öğrenci Aktif Projesini Öğretmenine veya Velisine Gönderebilir -->
        <button
          v-if="canSubmitProject"
          type="button"
          @click="$emit('submit-to-teacher')"
          class="px-2.5 sm:px-3 py-1.5 sm:py-2 rounded-2xl bg-[#4ade80] hover:bg-emerald-400 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none text-slate-950 text-xs font-black transition flex items-center gap-1.5 cursor-pointer"
          :title="isIndividualStudent ? 'Bu projeyi velinle paylaş' : 'Bu projeyi öğretmenin ve velinle paylaşmak için gönder'"
        >
          <span>📤</span>
          <span class="hidden md:inline">{{ isIndividualStudent ? 'Velimle Paylaş' : 'Öğretmenime Gönder' }}</span>
        </button>

        <!-- Projelerim Butonu -->
        <button
          type="button"
          @click="$emit('open-projects')"
          class="px-2.5 sm:px-3 py-1.5 sm:py-2 rounded-2xl bg-[#fde047] hover:bg-[#facc15] border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none text-slate-900 text-xs font-black transition flex items-center gap-1.5 cursor-pointer"
          title="Projelerim Menüsünü Aç"
        >
          <span class="text-sm">📂</span>
          <span class="hidden sm:inline">Projelerim</span>
          <span
            v-if="projectsCount !== undefined"
            class="px-1.5 py-0.2 rounded-full bg-amber-600 text-white text-[10px] font-black border border-slate-900"
          >
            {{ projectsCount }}
          </span>
        </button>

        <!-- Proje Fikirleri Butonu -->
        <button
          type="button"
          @click="$emit('open-ideas')"
          class="px-2.5 sm:px-3 py-1.5 sm:py-2 rounded-2xl bg-[#fef08a] hover:bg-[#fde047] border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none text-slate-900 text-xs font-black transition flex items-center gap-1.5 cursor-pointer"
          title="Elindeki malzemelerle yapabileceğin proje fikirlerini keşfet"
        >
          <span class="text-sm">💡</span>
          <span class="hidden md:inline">Fikirler</span>
        </button>

        <!-- Malzeme Çantam Butonu -->
        <button
          type="button"
          @click="$emit('open-inventory')"
          class="px-2.5 sm:px-3 py-1.5 sm:py-2 rounded-2xl bg-[#e2d5c3] hover:bg-[#d6c5b0] border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none text-slate-900 text-xs font-black transition flex items-center gap-1.5 cursor-pointer"
          title="Sınıf / Elektronik Malzeme Çantamı Aç"
        >
          <span class="text-sm">🧰</span>
          <span class="hidden sm:inline">Çantam</span>
          <span class="px-1.5 py-0.2 rounded-full bg-emerald-500 text-white text-[10px] font-black border border-slate-900">
            {{ inventoryCount }}
          </span>
        </button>

        <!-- Otomatik Kayıt -->
        <button
          type="button"
          @click="$emit('toggle-auto-save')"
          :class="[
            'px-2 sm:px-2.5 py-1.5 sm:py-2 rounded-2xl border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none text-xs font-black transition flex items-center gap-1 cursor-pointer',
            autoSave ? 'bg-emerald-100 text-emerald-950 hover:bg-emerald-200' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
          ]"
        >
          <span class="text-xs">💾</span>
          <span class="hidden lg:inline text-[11px]">{{ autoSave ? 'Oto-Kayıt' : 'Manuel' }}</span>
        </button>

        <!-- Projeyi Sıfırla -->
        <button
          type="button"
          @click="$emit('reset-or-close')"
          class="w-8 h-8 rounded-xl bg-amber-300 hover:bg-amber-400 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] active:translate-y-0.5 active:shadow-none text-slate-950 font-black text-xs flex items-center justify-center cursor-pointer transition shrink-0"
          title="Yeni Boş Proje Aç"
        >
          ↺
        </button>

        <!-- Güvenli Çıkış Butonu -->
        <button
          type="button"
          @click="$emit('logout')"
          class="px-2.5 py-1.5 sm:py-2 rounded-xl bg-rose-500 hover:bg-rose-600 border-2 border-slate-900 shadow-[0_3px_0_#9f1239] active:translate-y-0.5 active:shadow-none text-white font-black text-xs flex items-center gap-1 cursor-pointer transition shrink-0"
          title="Güvenli Çıkış Yap"
        >
          <span>🚪</span>
          <span class="hidden sm:inline">Çıkış</span>
        </button>
      </div>

    </div>
  </header>
</template>

<script setup lang="ts">
defineProps<{
  currentStep: number;
  inventoryCount: number;
  projectsCount?: number;
  autoSave?: boolean;
  userDisplayName?: string;
  userAvatar?: string;
  institutionName?: string | null;
  remainingProjects?: number | null;
  canSubmitProject?: boolean;
  showBackToPanel?: boolean;
  isIndividualStudent?: boolean;
  unreadNotificationsCount?: number;
}>();

defineEmits<{
  (e: 'go-step', stepNum: number): void;
  (e: 'open-projects'): void;
  (e: 'open-ideas'): void;
  (e: 'open-inventory'): void;
  (e: 'open-parent-pairing'): void;
  (e: 'toggle-auto-save'): void;
  (e: 'reset-or-close'): void;
  (e: 'submit-to-teacher'): void;
  (e: 'back-to-panel'): void;
  (e: 'logout'): void;
}>();

const steps = [
  { num: 1, title: 'Hayal Et' },
  { num: 2, title: 'Devreyi Kur' },
  { num: 3, title: 'Nasıl Çalışacak?' },
  { num: 4, title: 'Çalıştır' },
];
</script>
