<script setup lang="ts">
import { ref, computed, onMounted } from 'vue';
import { api } from '../api/client';
import type { AuthUser } from '../types/auth';
import type { SavedProjectEntry } from '../types/project';

const props = defineProps<{
  user: AuthUser | null;
}>();

defineEmits<{
  (e: 'open-studio'): void;
  (e: 'logout'): void;
  (e: 'refresh-user'): void;
}>();

const activeTab = ref<'users' | 'classes' | 'projects' | 'audit'>('users');
const users = ref<any[]>([]);
const classes = ref<any[]>([]);
const parentLinks = ref<any[]>([]);
const projects = ref<SavedProjectEntry[]>([]);
const auditLogs = ref<any[]>([]);

const msgBanner = ref('');
const errBanner = ref('');

// Yeni Kullanıcı Formu
const newUserRole = ref('student');
const newDisplayName = ref('');
const newAvatar = ref('🧑‍🚀');
const newPin = ref('');
const newUsername = ref('');
const newEmail = ref('');
const newPassword = ref('');

// Yeni Sınıf ve Eşleştirmeler
const newClassName = ref('');
const newClassGrade = ref('');
const assignClassId = ref('');
const assignTeacherId = ref('');
const assignStudentId = ref('');
const linkParentId = ref('');
const linkStudentId = ref('');

// Kurum Ayarları (yalnız school_admin değiştirebilir)
const institutionNameInput = ref(props.user?.institution_name || '');

const teachers = computed(() => users.value.filter((u) => u.role === 'teacher'));
const students = computed(() => users.value.filter((u) => u.role === 'student'));
const parents = computed(() => users.value.filter((u) => u.role === 'parent'));

async function loadAll() {
  errBanner.value = '';
  try {
    const [u, c, pl, pr, al] = await Promise.all([
      api.getSchoolUsers(),
      api.getSchoolClasses(),
      api.getParentLinks(),
      api.getSavedProjects(),
      api.getAuditLogs(),
    ]);
    users.value = u;
    classes.value = c;
    parentLinks.value = pl;
    projects.value = pr;
    auditLogs.value = al;
    if (c.length > 0 && !assignClassId.value) assignClassId.value = c[0].id;
  } catch (err: any) {
    errBanner.value = err?.message || 'Kurum verileri yüklenemedi.';
  }
}

async function handleCreateUser() {
  errBanner.value = '';
  try {
    const payload: any = {
      role: newUserRole.value,
      display_name: newDisplayName.value,
      avatar: newAvatar.value,
    };
    if (newUserRole.value === 'student') {
      payload.pin = newPin.value;
    } else {
      payload.username = newUsername.value || undefined;
      payload.email = newEmail.value || undefined;
      payload.password = newPassword.value;
    }
    await api.createSchoolUser(payload);
    newDisplayName.value = '';
    newPin.value = '';
    newUsername.value = '';
    newEmail.value = '';
    newPassword.value = '';
    msgBanner.value = 'Kullanıcı başarıyla oluşturuldu!';
    await loadAll();
  } catch (err: any) {
    errBanner.value = err?.message || 'Kullanıcı oluşturulamadı.';
  }
}

async function handleDeleteUser(userId: string) {
  errBanner.value = '';
  try {
    await api.deleteSchoolUser(userId);
    msgBanner.value = 'Kullanıcı silindi.';
    await loadAll();
  } catch (err: any) {
    errBanner.value = err?.message || 'Kullanıcı silinemedi.';
  }
}

async function handleCreateClass() {
  errBanner.value = '';
  try {
    await api.createSchoolClass(newClassName.value, newClassGrade.value);
    newClassName.value = '';
    newClassGrade.value = '';
    msgBanner.value = 'Yeni sınıf oluşturuldu ve giriş kodu üretildi!';
    await loadAll();
  } catch (err: any) {
    errBanner.value = err?.message || 'Sınıf oluşturulamadı.';
  }
}

async function handleAssignTeacher() {
  if (!assignClassId.value || !assignTeacherId.value) return;
  try {
    await api.assignTeacherToClass(assignClassId.value, assignTeacherId.value);
    msgBanner.value = 'Öğretmen sınıfa atandı!';
    await loadAll();
  } catch (err: any) {
    errBanner.value = err?.message || 'Atama başarısız.';
  }
}

async function handleAssignStudent() {
  if (!assignClassId.value || !assignStudentId.value) return;
  try {
    await api.assignStudentToClass(assignClassId.value, assignStudentId.value);
    msgBanner.value = 'Öğrenci sınıfa kaydedildi!';
    await loadAll();
  } catch (err: any) {
    errBanner.value = err?.message || 'Atama başarısız.';
  }
}

async function handleCreateParentLink() {
  if (!linkParentId.value || !linkStudentId.value) return;
  try {
    await api.createParentLink(linkParentId.value, linkStudentId.value);
    msgBanner.value = 'Veli ↔ Öğrenci eşleştirmesi tamamlandı!';
    await loadAll();
  } catch (err: any) {
    errBanner.value = err?.message || 'Eşleştirme yapılamadı.';
  }
}

async function handleUpdateInstName() {
  errBanner.value = '';
  try {
    await api.updateSchoolInstitution(institutionNameInput.value);
    msgBanner.value = 'Kurum adı güncellendi!';
  } catch (err: any) {
    errBanner.value = err?.message || 'Kurum ayarları güncellenemedi.';
  }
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
          🏫
        </div>
        <div>
          <h1 class="text-lg sm:text-xl font-black text-slate-900">
            Kurum Yönetim Paneli ({{ user?.role === 'school_staff' ? 'Müdür Yardımcısı' : 'Okul Müdürü' }})
          </h1>
          <p class="text-xs font-extrabold text-slate-700">
            {{ user?.institution_name }} • {{ user?.display_name }}
          </p>
        </div>
      </div>

      <div class="flex items-center gap-2">
        <button
          type="button"
          @click="$emit('open-studio')"
          class="px-4 py-2 rounded-2xl bg-[#fde047] hover:bg-[#fbbf24] border-2 border-slate-900 shadow-[0_3px_0_#0f172a] font-black text-xs cursor-pointer"
        >
          🚀 Stüdyoyu Gör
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
      <div v-if="msgBanner" class="p-3 rounded-2xl bg-emerald-100 border-2 border-slate-900 text-xs font-black text-emerald-950 flex justify-between">
        <span>✅ {{ msgBanner }}</span>
        <button type="button" @click="msgBanner = ''" class="cursor-pointer">✕</button>
      </div>
      <div v-if="errBanner" class="p-3 rounded-2xl bg-rose-100 border-2 border-slate-900 text-xs font-black text-rose-950 flex justify-between">
        <span>⚠️ {{ errBanner }}</span>
        <button type="button" @click="errBanner = ''" class="cursor-pointer">✕</button>
      </div>

      <!-- Kurum Ayarı Bandı (Yalnız school_admin düzenleyebilir) -->
      <div v-if="user?.role === 'school_admin'" class="bg-white rounded-2xl p-3.5 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] flex flex-wrap items-center justify-between gap-2">
        <span class="text-xs font-black text-slate-800">🏫 Kurum Adı Ayarı:</span>
        <div class="flex items-center gap-2">
          <input
            v-model="institutionNameInput"
            type="text"
            class="px-3 py-1.5 rounded-xl border-2 border-slate-900 text-xs font-bold"
          />
          <button
            type="button"
            @click="handleUpdateInstName"
            class="px-3.5 py-1.5 rounded-xl bg-sky-200 hover:bg-sky-300 border-2 border-slate-900 font-black text-xs cursor-pointer"
          >
            Güncelle
          </button>
        </div>
      </div>

      <!-- Sekmeler -->
      <div class="flex flex-wrap gap-2">
        <button
          v-for="t in [
            { id: 'users', label: `👥 Kullanıcılar (${users.length})` },
            { id: 'classes', label: `🏫 Sınıflar & Eşleştirmeler (${classes.length})` },
            { id: 'projects', label: `📂 Kurum Projeleri (${projects.length})` },
            { id: 'audit', label: `🛡️ Denetim Kayıtları (${auditLogs.length})` }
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

      <!-- SEKME 1: KULLANICILAR -->
      <div v-if="activeTab === 'users'" class="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <form @submit.prevent="handleCreateUser" class="lg:col-span-5 bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-3">
          <h3 class="text-base font-black text-slate-900">➕ Yeni Kullanıcı Ekle</h3>
          <div class="grid grid-cols-2 gap-2">
            <div>
              <label class="block text-[11px] font-black mb-1">Rol</label>
              <select v-model="newUserRole" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-black bg-sky-50">
                <option value="student">Öğrenci (PIN)</option>
                <option value="teacher">Öğretmen</option>
                <option value="parent">Veli</option>
                <option value="school_staff">Müdür Yardımcısı</option>
              </select>
            </div>
            <div>
              <label class="block text-[11px] font-black mb-1">Avatar</label>
              <select v-model="newAvatar" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-sm bg-white">
                <option v-for="av in ['🧑‍🚀','🦄','🤖','🦊','🐼','🦁','👩‍🏫','👨‍🏫','👪']" :key="av" :value="av">{{ av }}</option>
              </select>
            </div>
          </div>

          <div>
            <label class="block text-[11px] font-black mb-1">Ad / Görünen İsim</label>
            <input v-model="newDisplayName" required type="text" placeholder="Örn: Zeynep veya Ayşe Öğretmen" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
          </div>

          <template v-if="newUserRole === 'student'">
            <div class="p-2.5 rounded-xl bg-amber-50 border border-amber-400 text-[11px] font-bold text-amber-950">
              🛡️ KVKK Veri Minimizasyonu: Öğrenciler için e-posta veya telefon bilgisi toplanmaz; yalnız 4-6 haneli PIN belirlenir.
            </div>
            <div>
              <label class="block text-[11px] font-black mb-1">Öğrenci PIN Kodu (4-6 Rakam)</label>
              <input v-model="newPin" required maxlength="6" placeholder="Örn: 4826" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-sm font-black tracking-widest" />
            </div>
          </template>

          <template v-else>
            <div>
              <label class="block text-[11px] font-black mb-1">Kullanıcı Adı</label>
              <input v-model="newUsername" type="text" placeholder="Örn: ogretmen_ali" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
            </div>
            <div>
              <label class="block text-[11px] font-black mb-1">E-posta (İsteğe Bağlı)</label>
              <input v-model="newEmail" type="email" placeholder="ali@okul.edu.tr" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
            </div>
            <div>
              <label class="block text-[11px] font-black mb-1">Parola (En Az 8 Karakter)</label>
              <input v-model="newPassword" required type="password" placeholder="••••••••" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
            </div>
          </template>

          <button type="submit" class="w-full py-2.5 rounded-2xl bg-[#4ade80] hover:bg-emerald-400 border-2 border-slate-900 shadow-[0_3px_0_#15803d] font-black text-xs cursor-pointer">
            Kullanıcıyı Kaydet ✨
          </button>
        </form>

        <div class="lg:col-span-7 bg-white rounded-3xl p-5 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] space-y-2 max-h-[70vh] overflow-y-auto">
          <h3 class="text-base font-black text-slate-900 mb-2">Kurumdaki Kayıtlı Kullanıcılar</h3>
          <div
            v-for="u in users"
            :key="u.id"
            class="p-3 rounded-2xl bg-slate-50 border-2 border-slate-900 flex items-center justify-between gap-2"
          >
            <div class="flex items-center gap-2.5 min-w-0">
              <span class="text-2xl">{{ u.avatar }}</span>
              <div class="min-w-0">
                <div class="text-xs font-black text-slate-900 truncate">{{ u.display_name }}</div>
                <div class="text-[11px] font-bold text-slate-500">
                  Rol: <strong class="uppercase">{{ u.role }}</strong>
                  <span v-if="u.username"> • @{{ u.username }}</span>
                </div>
              </div>
            </div>
            <button
              v-if="u.id !== user?.id"
              type="button"
              @click="handleDeleteUser(u.id)"
              class="px-2.5 py-1 rounded-xl bg-rose-100 hover:bg-rose-200 border border-slate-900 text-[11px] font-black text-rose-900 cursor-pointer"
            >
              Çıkar
            </button>
          </div>
        </div>
      </div>

      <!-- SEKME 2: SINIFLAR VE EŞLEŞTİRMELER -->
      <div v-else-if="activeTab === 'classes'" class="space-y-4">
        <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
          <!-- Yeni Sınıf -->
          <form @submit.prevent="handleCreateClass" class="bg-white rounded-3xl p-4 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] space-y-2.5">
            <h4 class="text-sm font-black">1️⃣ Yeni Sınıf Oluştur</h4>
            <input v-model="newClassName" required placeholder="Örn: 5-A Robotik" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
            <input v-model="newClassGrade" placeholder="Seviye (Örn: 5. Sınıf)" class="w-full px-3 py-2 rounded-xl border-2 border-slate-900 text-xs font-bold" />
            <button type="submit" class="w-full py-2 rounded-xl bg-[#fde047] border-2 border-slate-900 font-black text-xs cursor-pointer">
              Sınıf Ekle
            </button>
          </form>

          <!-- Sınıf <-> Öğretmen / Öğrenci -->
          <div class="bg-white rounded-3xl p-4 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] space-y-2">
            <h4 class="text-sm font-black">2️⃣ Öğretmen / Öğrenci ↔ Sınıf</h4>
            <select v-model="assignClassId" class="w-full px-3 py-1.5 rounded-xl border-2 border-slate-900 text-xs font-bold bg-sky-50">
              <option v-for="c in classes" :key="c.id" :value="c.id">{{ c.name }} ({{ c.join_code }})</option>
            </select>
            <div class="flex gap-1.5">
              <select v-model="assignTeacherId" class="flex-1 px-2 py-1.5 rounded-xl border-2 border-slate-900 text-xs font-bold">
                <option value="">Öğretmen seç...</option>
                <option v-for="t in teachers" :key="t.id" :value="t.id">{{ t.display_name }}</option>
              </select>
              <button type="button" @click="handleAssignTeacher" class="px-3 py-1.5 rounded-xl bg-emerald-200 border-2 border-slate-900 text-xs font-black cursor-pointer">Ata</button>
            </div>
            <div class="flex gap-1.5">
              <select v-model="assignStudentId" class="flex-1 px-2 py-1.5 rounded-xl border-2 border-slate-900 text-xs font-bold">
                <option value="">Öğrenci seç...</option>
                <option v-for="s in students" :key="s.id" :value="s.id">{{ s.display_name }}</option>
              </select>
              <button type="button" @click="handleAssignStudent" class="px-3 py-1.5 rounded-xl bg-emerald-200 border-2 border-slate-900 text-xs font-black cursor-pointer">Ekle</button>
            </div>
          </div>

          <!-- Veli <-> Öğrenci -->
          <div class="bg-white rounded-3xl p-4 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] space-y-2">
            <h4 class="text-sm font-black">3️⃣ Veli ↔ Öğrenci Eşleştir</h4>
            <select v-model="linkParentId" class="w-full px-3 py-1.5 rounded-xl border-2 border-slate-900 text-xs font-bold">
              <option value="">Veli seç...</option>
              <option v-for="p in parents" :key="p.id" :value="p.id">{{ p.display_name }}</option>
            </select>
            <select v-model="linkStudentId" class="w-full px-3 py-1.5 rounded-xl border-2 border-slate-900 text-xs font-bold">
              <option value="">Öğrenci seç...</option>
              <option v-for="s in students" :key="s.id" :value="s.id">{{ s.display_name }}</option>
            </select>
            <button type="button" @click="handleCreateParentLink" class="w-full py-2 rounded-xl bg-[#4ade80] border-2 border-slate-900 font-black text-xs cursor-pointer">
              Eşleştir 🔗
            </button>
          </div>
        </div>

        <!-- Mevcut Sınıflar Özeti -->
        <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div v-for="c in classes" :key="c.id" class="bg-white rounded-2xl p-4 border-2 border-slate-900 space-y-1.5">
            <div class="flex justify-between items-center">
              <span class="font-black text-sm">🏫 {{ c.name }}</span>
              <span class="px-2.5 py-0.5 rounded-lg bg-[#fef08a] border border-slate-900 text-xs font-black">Kod: {{ c.join_code }}</span>
            </div>
            <div class="text-xs font-bold text-slate-600">
              Öğretmenler: {{ c.teachers?.map((t: any) => t.display_name).join(', ') || 'Atanmadı' }}
            </div>
            <div class="text-xs font-bold text-slate-600">
              Öğrenciler ({{ c.students?.length || 0 }}): {{ c.students?.map((s: any) => s.display_name).join(', ') || 'Yok' }}
            </div>
          </div>
        </div>
      </div>

      <!-- SEKME 3: KURUM PROJELERİ -->
      <div v-else-if="activeTab === 'projects'" class="grid grid-cols-1 md:grid-cols-2 gap-3">
        <div v-for="p in projects" :key="p.id" class="bg-white rounded-2xl p-4 border-2 border-slate-900 shadow-[0_3px_0_#0f172a] space-y-1.5">
          <div class="flex justify-between items-center">
            <span class="font-black text-sm">{{ p.project.proje_adi }}</span>
            <span class="px-2 py-0.5 rounded-lg bg-emerald-100 border border-slate-900 text-[10px] font-black uppercase">{{ p.status }}</span>
          </div>
          <p class="text-xs font-bold text-slate-600">Öğrenci: {{ p.owner_student_name || p.owner_student_id }} • {{ p.created_at }}</p>
          <p v-if="p.teacher_note" class="text-xs font-bold text-indigo-800">Öğretmen Notu: {{ p.teacher_note }}</p>
        </div>
      </div>

      <!-- SEKME 4: AUDIT LOG -->
      <div v-else class="bg-white rounded-3xl p-4 border-[3px] border-slate-900 shadow-[0_4px_0_#0f172a] overflow-x-auto">
        <h3 class="text-sm font-black mb-2">🛡️ Kurum Denetim Günlüğü (Audit Log)</h3>
        <table class="w-full text-left text-xs font-bold border-collapse">
          <thead>
            <tr class="border-b-2 border-slate-900 text-slate-600">
              <th class="py-2 px-2">Zaman</th>
              <th class="py-2 px-2">Eylem</th>
              <th class="py-2 px-2">Rol</th>
              <th class="py-2 px-2">Hedef</th>
              <th class="py-2 px-2">IP</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="log in auditLogs" :key="log.id" class="border-b border-slate-200">
              <td class="py-1.5 px-2 font-mono text-[11px]">{{ log.created_at?.slice(0, 19).replace('T', ' ') }}</td>
              <td class="py-1.5 px-2 font-black text-slate-900">{{ log.action }}</td>
              <td class="py-1.5 px-2">{{ log.actor_role }}</td>
              <td class="py-1.5 px-2">{{ log.target_type }} ({{ log.target_id?.slice(0, 10) }})</td>
              <td class="py-1.5 px-2 font-mono text-[11px]">{{ log.ip_address || '-' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </main>
  </div>
</template>
