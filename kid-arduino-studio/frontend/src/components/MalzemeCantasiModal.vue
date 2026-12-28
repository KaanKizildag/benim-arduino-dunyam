<template>
  <div v-if="isOpen">
    <!-- Karartma Arka Planı -->
    <div
      class="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-2 sm:p-4"
      @click.self="$emit('close')"
    >
      <!-- Modal Kutusu -->
      <div class="bg-white rounded-[32px] border-[3px] border-slate-900 shadow-[0_12px_0_rgba(15,23,42,0.3)] max-w-6xl w-full overflow-hidden flex flex-col max-h-[92vh] animate-in fade-in zoom-in-95 duration-150">
        
        <!-- ÜST BAŞLIK ÇUBUĞU (Nane Yeşili Banner) -->
        <div class="px-5 py-3.5 bg-[#a7f3d0] border-b-[3px] border-slate-900 flex items-center justify-between shrink-0">
          <div class="flex items-center gap-3">
            <div class="w-10 h-10 rounded-2xl bg-white/90 border-2 border-slate-900 flex items-center justify-center text-2xl shadow-xs">
              🧰
            </div>
            <div>
              <h2 class="text-base sm:text-xl font-black text-slate-900 tracking-tight leading-tight">
                Malzeme Çantam
              </h2>
              <span class="text-[11px] font-bold text-slate-700">
                Projende kullanabileceğin elektronikler ({{ selectedCount }} parça çantada)
              </span>
            </div>
          </div>

          <!-- Kırmızı Kare Kapat Butonu -->
          <button
            type="button"
            @click="$emit('close')"
            class="w-8 h-8 rounded-xl bg-rose-500 hover:bg-rose-600 active:translate-y-0.5 text-white font-black text-sm flex items-center justify-center border-2 border-slate-900 shadow-[0_2px_0_#9f1239] cursor-pointer transition"
          >
            ✕
          </button>
        </div>

        <!-- FİLTRE VE ARAMA ŞERİDİ -->
        <div class="p-3 bg-slate-50 border-b-2 border-slate-900 flex flex-wrap items-center justify-between gap-2 shrink-0">
          <!-- Arama Kutusu -->
          <div class="relative flex-1 min-w-[200px]">
            <span class="absolute left-3 top-2 text-slate-400 text-xs">🔍</span>
            <input
              v-model="searchQuery"
              type="text"
              placeholder="Elektronik ara... (örn: servo, ldr, lcd, buzzer, uno, nano)"
              class="w-full pl-8 pr-3 py-1.5 rounded-xl border-2 border-slate-900 text-xs font-bold bg-white focus:outline-hidden focus:ring-2 focus:ring-teal-400"
            />
          </div>

          <!-- Hızlı Seçim Butonları -->
          <div class="flex items-center gap-1.5 text-xs">
            <button
              type="button"
              @click="selectAllFiltered"
              class="px-2.5 py-1 rounded-xl bg-white hover:bg-slate-100 border-2 border-slate-900 text-slate-800 font-black cursor-pointer shadow-xs active:translate-y-0.5"
            >
              Hepsini Seç
            </button>
            <button
              type="button"
              @click="resetToDefault"
              class="px-2.5 py-1 rounded-xl bg-amber-100 hover:bg-amber-200 border-2 border-slate-900 text-slate-900 font-black cursor-pointer shadow-xs active:translate-y-0.5"
            >
              Temel Set
            </button>
            <button
              type="button"
              @click="clearAll"
              class="px-2.5 py-1 rounded-xl bg-rose-50 hover:bg-rose-100 border-2 border-slate-900 text-rose-700 font-black cursor-pointer shadow-xs active:translate-y-0.5"
            >
              Temizle
            </button>
          </div>
        </div>

        <!-- KATEGORİ SEKMELERİ -->
        <div class="px-3 py-2 bg-white border-b border-slate-200 flex items-center gap-1.5 overflow-x-auto shrink-0 select-none">
          <button
            v-for="cat in categories"
            :key="cat.id"
            type="button"
            @click="activeCategory = cat.id"
            :class="[
              'px-3 py-1 rounded-xl text-xs font-black transition-all cursor-pointer whitespace-nowrap border-2',
              activeCategory === cat.id
                ? 'bg-amber-400 text-slate-950 border-slate-900 shadow-[0_2px_0_#b45309]'
                : 'bg-slate-100 text-slate-700 border-transparent hover:bg-slate-200'
            ]"
          >
            <span>{{ cat.icon }}</span>
            <span class="ml-1">{{ cat.label }}</span>
            <span class="ml-1 text-[10px] opacity-70">({{ getCategoryCount(cat.id) }})</span>
          </button>
        </div>

        <!-- ELEKTRONİK PARÇALAR IZGARASI -->
        <div class="flex-1 overflow-y-auto p-4 sm:p-5 grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4 bg-slate-50 content-start">
          <div
            v-for="item in filteredElectronics"
            :key="item.id"
            @click="toggleItem(item.id)"
            :class="[
              'p-3.5 rounded-3xl border-[2.5px] border-slate-900 flex flex-col items-center justify-between text-center relative select-none cursor-pointer transition-all shadow-[0_4px_0_#0f172a] hover:-translate-y-0.5 active:translate-y-0.5 active:shadow-none',
              isSelected(item.id) ? (item.color || 'bg-[#bbf7d0]') : 'bg-white hover:bg-slate-50'
            ]"
          >
            <!-- Malzeme Çantasına Özel Büyük Komponent Görseli -->
            <div
              v-if="item.imageSrc"
              class="w-full h-36 sm:h-40 rounded-2xl bg-white border-2 border-slate-900/15 flex items-center justify-center overflow-hidden relative shadow-xs select-none pointer-events-none mb-3 p-2"
            >
              <img
                :src="item.imageSrc"
                :alt="item.name"
                loading="lazy"
                class="w-full h-full object-contain"
              />
            </div>
            <div
              v-else
              class="w-full h-36 sm:h-40 rounded-2xl bg-white border-2 border-slate-900/15 flex items-center justify-center overflow-hidden relative shadow-xs select-none pointer-events-none mb-3"
            >
              <div class="scale-[1.9] origin-center">
                <WokwiComponentPreview :item-id="item.id" :icon="item.icon" />
              </div>
            </div>

            <!-- İsim ve Etiket -->
            <div class="w-full px-1">
              <span class="text-sm sm:text-base font-black text-slate-900 block leading-snug">
                {{ item.name }}
              </span>
              <span class="text-xs font-bold text-slate-600 block mt-1 leading-snug line-clamp-2">
                {{ item.tag }}
              </span>
            </div>

            <!-- Seçili Onay Rozeti -->
            <span
              v-if="isSelected(item.id)"
              class="absolute -top-2 -right-2 w-8 h-8 rounded-full bg-emerald-500 border-2 border-slate-900 text-white font-black text-sm flex items-center justify-center shadow-[0_2px_0_#0f172a]"
            >
              ✓
            </span>
          </div>

          <!-- Arama Sonucu Yoksa -->
          <div v-if="filteredElectronics.length === 0" class="col-span-full py-12 text-center flex flex-col items-center justify-center text-slate-400">
            <span class="text-4xl mb-2">🔍</span>
            <span class="text-sm font-black text-slate-600">Aradığınız kriterde malzeme bulunamadı.</span>
            <button
              type="button"
              @click="searchQuery = ''; activeCategory = 'all'"
              class="mt-3 px-3 py-1 rounded-xl bg-white border border-slate-300 text-xs font-bold text-slate-700"
            >
              Filtreleri Temizle
            </button>
          </div>
        </div>

        <!-- ALT ÇUBUK: ENVENTER BİLGİSİ, FİKİRLER ATÖLYESİNE GEÇİŞ VE KAYDET -->
        <div class="p-3.5 sm:p-4 bg-white border-t-[3px] border-slate-900 flex flex-col sm:flex-row items-center justify-between gap-3 shrink-0">
          <div class="flex items-center gap-2">
            <span class="text-xs font-bold text-slate-700">
              Toplam <strong>{{ selectedCount }}</strong> malzeme çantanda seçili.
            </span>
          </div>

          <div class="flex items-center gap-2">
            <!-- Proje Fikirleri Atölyesi Butonu -->
            <button
              type="button"
              @click="$emit('open-ideas'); $emit('close')"
              class="px-4 py-2.5 rounded-2xl bg-[#fef08a] hover:bg-[#fde047] active:translate-y-0.5 text-slate-950 font-black text-xs border-2 border-slate-900 shadow-[0_2px_0_#ca8a04] transition flex items-center gap-1.5 cursor-pointer"
            >
              <span>💡</span>
              <span>Proje Fikirlerini Gör</span>
            </button>

            <!-- Kaydet Butonu -->
            <button
              type="button"
              @click="handleSave"
              class="px-6 py-2.5 rounded-2xl bg-gradient-to-r from-[#4ade80] to-[#22c55e] hover:from-[#86efac] hover:to-[#16a34a] active:translate-y-0.5 text-slate-950 font-black text-xs sm:text-sm border-2 border-slate-900 shadow-[0_3px_0_#15803d] transition flex items-center gap-1.5 cursor-pointer"
            >
              <span>Çantayı Kaydet 🎒</span>
            </button>
          </div>
        </div>

      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue';
import type { InventoryItem } from '../types/project';
import WokwiComponentPreview from './WokwiComponentPreview.vue';

const props = defineProps<{
  isOpen: boolean;
  selectedInventory: string[];
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'open-ideas'): void;
  (e: 'save', inventory: string[]): void;
  (e: 'use-idea', payload: { inventory: string[]; prompt: string }): void;
}>();

const LEGACY_ID_MAP: Record<string, string> = {
  BLUETOOTH_HC06: 'BLUETOOTH_HC05',
  LDR_DISCRETE: 'LDR_SENSOR',
  LDR_MODULE: 'LDR_SENSOR',
  ACTIVE_BUZZER: 'BUZZER',
};

function normalizeInventoryIds(ids: string[]): string[] {
  return Array.from(new Set(ids.map((id) => LEGACY_ID_MAP[id] || id)));
}

const selectedItems = ref<string[]>(normalizeInventoryIds(props.selectedInventory));
const searchQuery = ref('');
const activeCategory = ref('all');

// Malzeme Çantası Parça Listesi (Eşleşen parçalarda özel komponent görselleri kullanılır)
const defaultElectronics: InventoryItem[] = [
  // 1. Geliştirme Kartları
  { id: 'ARDUINO_UNO', name: 'Arduino Uno R3', icon: '🟦', tag: 'Standart Geliştirme Kartı', category: 'board', color: 'bg-[#bbf7d0]', imageSrc: '/components/arduino_uno_r3.png' },
  { id: 'ARDUINO_NANO', name: 'Arduino Nano', icon: '🎛️', tag: 'Kompakt Mini Kart', category: 'board', color: 'bg-[#bbf7d0]', imageSrc: '/components/arduino_nano.png' },
  { id: 'ARDUINO_MEGA', name: 'Arduino Mega 2560', icon: '🏢', tag: '54 Pinli Güçlü Kart', category: 'board', color: 'bg-[#bbf7d0]' },
  { id: 'ESP32', name: 'ESP32 DevKit V1', icon: '📡', tag: 'WiFi & Bluetooth Modülü', category: 'board', color: 'bg-[#bbf7d0]' },

  // 2. Breadboard & Bağlantı
  { id: 'BREADBOARD', name: 'Breadboard (Devre Tahtası)', icon: '🍞', tag: '30 Sütun Lehimleme Gerektirmeyen Tahta', category: 'passive', color: 'bg-amber-50', imageSrc: '/components/breadboard.png' },

  // 3. Işıklar ve Göstergeler
  { id: 'LED_RED', name: 'Kırmızı LED', icon: '🔴', tag: 'Parlak Kırmızı Işık', category: 'light_display', color: 'bg-[#ffe4e6]', imageSrc: '/components/kirmizi_led.png' },
  { id: 'LED_GREEN', name: 'Yeşil LED', icon: '🟢', tag: 'Parlak Yeşil Işık', category: 'light_display', color: 'bg-[#dcfce7]', imageSrc: '/components/yesil_led.png' },
  { id: 'LED_BLUE', name: 'Mavi LED', icon: '🔵', tag: 'Parlak Mavi Işık', category: 'light_display', color: 'bg-[#dbeafe]', imageSrc: '/components/mavi_led.png' },
  { id: 'LED_YELLOW', name: 'Sarı LED', icon: '🟡', tag: 'Parlak Sarı Işık', category: 'light_display', color: 'bg-[#fef9c3]', imageSrc: '/components/sari_led.png' },
  { id: 'LED_RGB', name: 'RGB LED', icon: '🌈', tag: 'Her Rengi Yakan LED', category: 'light_display', color: 'bg-[#f3e8ff]', imageSrc: '/components/rgb_led_4_bacakli.png' },
  { id: 'LCD_16X2_I2C', name: '16x2 LCD Ekran', icon: '📟', tag: 'Mavi I2C Karakter Ekran', category: 'light_display', color: 'bg-[#e0f2fe]', imageSrc: '/components/16x2_lcd_ekran.png' },
  { id: 'SEVEN_SEGMENT', name: '7-Segment Ekran', icon: '8️⃣', tag: 'Sayısal Gösterge', category: 'light_display', color: 'bg-[#fef3c7]', imageSrc: '/components/tekli_7_segment_ekran.png' },
  { id: 'OLED_096_I2C', name: '0.96" OLED Ekran', icon: '📺', tag: 'SSD1306 Grafik Ekran', category: 'light_display', color: 'bg-[#e0f2fe]', imageSrc: '/components/0_96_oled_ekran.png' },

  // 4. Dirençler ve Pasifler
  { id: 'RESISTOR_220', name: '220Ω Direnç', icon: '🟤', tag: 'LED Akım Koruyucu', category: 'passive', color: 'bg-[#fef3c7]', imageSrc: '/components/direnc_220ohm.png' },
  { id: 'RESISTOR_1K', name: '1kΩ Direnç', icon: '🟤', tag: 'Sinyal Direnci', category: 'passive', color: 'bg-[#fef3c7]', imageSrc: '/components/direnc_1kohm.png' },
  { id: 'RESISTOR_10K', name: '10kΩ Direnç', icon: '🟤', tag: 'Pull-up Sensör Direnci', category: 'passive', color: 'bg-[#fef3c7]', imageSrc: '/components/direnc_10kohm.png' },
  { id: 'POTENTIOMETER', name: '10kΩ Potansiyometre', icon: '🎚️', tag: 'Ayarlanabilir Döner Direnç', category: 'passive', color: 'bg-[#e2e8f0]', imageSrc: '/components/potansiyometre.png' },
  { id: 'PUSH_BUTTON', name: 'Push Buton', icon: '🔘', tag: 'Basmalı Düğme', category: 'passive', color: 'bg-[#f1f5f9]', imageSrc: '/components/tactile_push_button.png' },
  { id: 'SLIDE_SWITCH', name: 'Sürgülü Anahtar', icon: '🔛', tag: 'Aç/Kapa Switch', category: 'passive', color: 'bg-[#f1f5f9]', imageSrc: '/components/surgulu_anahtar_slide_switch.png' },

  // 5. Sensörler
  { id: 'BLUETOOTH_HC05', name: 'Bluetooth Modülü (HC-05)', icon: '📶', tag: 'Kablosuz Seri Haberleşme', category: 'sensor', color: 'bg-[#e0f2fe]', imageSrc: '/components/hc_05_bluetooth_modulu.png' },
  { id: 'LDR_SENSOR', name: 'Işık Sensörü (LDR)', icon: '☀️', tag: 'Oda Işığı Seviyesi Ölçer', category: 'sensor', color: 'bg-[#fed7aa]', imageSrc: '/components/ldr_isik_sensoru.png' },
  { id: 'HCSR04', name: 'HC-SR04 Mesafe Sensörü', icon: '🦇', tag: 'Ultrasonik Mesafe Ölçer', category: 'sensor', color: 'bg-[#bae6fd]', imageSrc: '/components/hc_sr04_mesafe_sensoru.png' },
  { id: 'PIR_SENSOR', name: 'PIR Hareket Sensörü', icon: '🚶', tag: 'İnsan ve Vücut Isısı Algılayıcı', category: 'sensor', color: 'bg-[#fed7aa]', imageSrc: '/components/pir_hareket_sensoru.png' },
  { id: 'DHT11', name: 'DHT22 Sıcaklık & Nem', icon: '🌡️', tag: 'Hava Sıcaklığı ve Nem Ölçer', category: 'sensor', color: 'bg-[#bae6fd]', imageSrc: '/components/dht11_sicaklik_nem.png' },
  { id: 'JOYSTICK_MODULE', name: 'Analog Joystick Modülü', icon: '🕹️', tag: 'X/Y Eksenli Oyun Çubuğu', category: 'sensor', color: 'bg-[#e2e8f0]', imageSrc: '/components/joystick_modulu.png' },
  { id: 'SOIL_MOISTURE', name: 'Toprak Nem Sensörü', icon: '🌱', tag: 'Bitki Toprak Nemi Ölçer', category: 'sensor', color: 'bg-[#dcfce7]', imageSrc: '/components/toprak_nem_sensoru.png' },
  { id: 'RAIN_SENSOR', name: 'Yağmur Sensörü', icon: '🌧️', tag: 'Su Damlası Dedektörü', category: 'sensor', color: 'bg-[#e0f2fe]', imageSrc: '/components/yagmur_sensoru.png' },
  { id: 'SOUND_SENSOR', name: 'Ses Mikrofon Modülü', icon: '🎤', tag: 'Alkış & Gürültü Algılar', category: 'sensor', color: 'bg-[#fed7aa]', imageSrc: '/components/ses_sensoru_mikrofon.png' },
  { id: 'MQ2_GAS', name: 'MQ-2 Gaz & Duman', icon: '💨', tag: 'Duman ve Gaz Algılayıcı', category: 'sensor', color: 'bg-[#fef3c7]', imageSrc: '/components/mq2_gaz_sensoru.png' },

  // 6. Motorlar, Ses ve Aktüatörler
  { id: 'MOTOR_DRIVER_L293D', name: 'L293D Motor Sürücü', icon: '🚗', tag: 'Çift DC Motor Sürücü Entegresi', category: 'actuator_sound', color: 'bg-[#fed7aa]' },
  { id: 'MOTOR_DRIVER_L298N', name: 'L298N Motor Sürücü', icon: '🏎️', tag: 'Güçlü Çift Motor Sürücü Modülü', category: 'actuator_sound', color: 'bg-[#fed7aa]', imageSrc: '/components/l298n_motor_surucu.png' },
  { id: 'BUZZER', name: 'Buzzer (Hoparlör)', icon: '🔊', tag: 'Melodi, Alarm ve Bip Sesi', category: 'actuator_sound', color: 'bg-[#e2e8f0]', imageSrc: '/components/buzzer.png' },
  { id: 'SERVO_SG90', name: 'SG90 Servo Motor', icon: '🦾', tag: '0-180 Derece Dönen Kol', category: 'actuator_sound', color: 'bg-[#bae6fd]', imageSrc: '/components/sg90_mikro_servo.png' },
  { id: 'DC_MOTOR_5V', name: '5V DC Motor', icon: '🌀', tag: 'Pervane ve Tekerlek Döndürücü', category: 'actuator_sound', color: 'bg-[#fed7aa]', imageSrc: '/components/dc_motor_pervane.png' },
  { id: 'RELAY_5V', name: '5V Röle Modülü', icon: '⚡', tag: 'Oda Lambası Anahtarı', category: 'actuator_sound', color: 'bg-[#fee2e2]', imageSrc: '/components/tekli_role_modulu.png' }
];

const categories = [
  { id: 'all', label: 'Tümü', icon: '🌟' },
  { id: 'board', label: 'Kartlar', icon: '🧠' },
  { id: 'sensor', label: 'Sensörler', icon: '👁️' },
  { id: 'light_display', label: 'Işık & Ekran', icon: '💡' },
  { id: 'actuator_sound', label: 'Motor & Ses', icon: '⚙️' },
  { id: 'passive', label: 'Temel Parça', icon: '🎛️' },
];

const filteredElectronics = computed(() => {
  let list = defaultElectronics;

  if (activeCategory.value !== 'all') {
    list = list.filter(item => item.category === activeCategory.value);
  }

  if (searchQuery.value.trim()) {
    const q = searchQuery.value.toLowerCase().trim();
    list = list.filter(item =>
      item.name.toLowerCase().includes(q) ||
      item.tag.toLowerCase().includes(q) ||
      item.id.toLowerCase().includes(q)
    );
  }

  return list;
});

const selectedCount = computed(() => selectedItems.value.length);

function getCategoryCount(catId: string): number {
  if (catId === 'all') return defaultElectronics.length;
  return defaultElectronics.filter(i => i.category === catId).length;
}

function isSelected(id: string): boolean {
  return selectedItems.value.includes(id);
}

function toggleItem(id: string) {
  if (selectedItems.value.includes(id)) {
    selectedItems.value = selectedItems.value.filter(i => i !== id);
  } else {
    selectedItems.value.push(id);
  }
}

function selectAllFiltered() {
  filteredElectronics.value.forEach(item => {
    if (!selectedItems.value.includes(item.id)) {
      selectedItems.value.push(item.id);
    }
  });
}

function clearAll() {
  selectedItems.value = [];
}

function resetToDefault() {
  selectedItems.value = [
    'ARDUINO_UNO',
    'BREADBOARD',
    'LED_RED',
    'RESISTOR_220',
    'LDR_SENSOR',
    'BUZZER'
  ];
}

function handleSave() {
  emit('save', selectedItems.value);
  emit('close');
}
</script>
