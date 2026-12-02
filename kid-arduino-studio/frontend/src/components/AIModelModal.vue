<script setup lang="ts">
/**
 * Bilgi amaçlı sunucu model özeti (API anahtarları ve model yönetimi sunucu tarafında
 * super_admin panelinde tutulur; istemci tarafında localStorage içinde asla saklanmaz).
 */
defineProps<{
  isOpen: boolean;
  currentModel: string;
}>();

defineEmits<{
  (e: 'close'): void;
}>();
</script>

<template>
  <div
    v-if="isOpen"
    class="fixed inset-0 z-50 bg-slate-900/75 backdrop-blur-xs flex items-center justify-center p-4 select-none"
    @click.self="$emit('close')"
  >
    <div class="bg-white rounded-[32px] border-[3px] border-slate-900 shadow-[0_14px_0_rgba(15,23,42,0.35)] max-w-md w-full max-h-[88vh] overflow-hidden flex flex-col">
      <div class="px-5 py-3.5 bg-[#bae6fd] border-b-[3px] border-slate-900 flex items-center justify-between shrink-0">
        <h3 class="text-base font-black text-slate-900">🤖 Yapay Zeka Asistanı</h3>
        <button
          type="button"
          @click="$emit('close')"
          class="w-8 h-8 rounded-xl bg-rose-500 text-white font-black text-sm border-2 border-slate-900 cursor-pointer"
        >
          ✕
        </button>
      </div>
      <div class="p-5 overflow-y-auto text-xs font-bold text-slate-700 space-y-2">
        <p>Aktif yapay zeka modeli ve güvenlik kotaları okul/sistem yöneticisi tarafından sunucu üzerinde güvenle yönetilmektedir.</p>
        <p class="px-3 py-2 rounded-xl bg-sky-50 border border-slate-900 font-black text-slate-900">
          Aktif Model: {{ currentModel }}
        </p>
      </div>
    </div>
  </div>
</template>
