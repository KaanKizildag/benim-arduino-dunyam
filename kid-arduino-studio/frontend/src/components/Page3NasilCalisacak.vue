<template>
  <div class="w-full max-w-6xl mx-auto flex-1 flex flex-col justify-between py-3 sm:py-5 px-3 sm:px-6 select-none">

    <!-- Ana Beyaz Kart -->
    <div class="w-full flex-1 bg-white rounded-[32px] sm:rounded-[36px] border-[3px] border-slate-900 shadow-[0_8px_0_rgba(15,23,42,0.12)] p-4 sm:p-7 relative overflow-hidden flex flex-col justify-between gap-4">

      <!-- Arka Plan Hafif Desen -->
      <div class="absolute inset-0 pointer-events-none opacity-15 select-none overflow-hidden">
        <svg class="w-full h-full text-slate-400" viewBox="0 0 1000 600" fill="none">
          <path d="M 280 80 Q 290 60, 310 80 Q 290 100, 280 80" stroke="currentColor" stroke-width="2" />
          <circle cx="820" cy="120" r="14" stroke="currentColor" stroke-width="2" stroke-dasharray="3,3" />
          <circle cx="700" cy="460" r="18" stroke="currentColor" stroke-width="2" />
        </svg>
      </div>

      <!-- ÜST PROJE VE BİLEŞEN ÖZET BAŞLIĞI -->
      <div class="relative z-10 flex flex-wrap items-center justify-between gap-2 pb-2 border-b-2 border-slate-100">
        <div>
          <span class="text-[10px] font-black uppercase tracking-wider text-slate-500 block">
            Koddan Türetilen Dinamik Akış Diyagramı
          </span>
          <h2 class="text-base sm:text-lg font-black text-slate-900">
            {{ projectName || 'Devremiz Nasıl Çalışacak?' }}
          </h2>
        </div>

        <!-- Devredeki Gerçek Aktif Parça Rozetleri -->
        <div class="flex flex-wrap items-center gap-1.5">
          <span
            v-for="comp in nonResistorComponents"
            :key="comp.id"
            class="px-2.5 py-1 rounded-xl bg-amber-100 border-2 border-slate-900 text-[11px] font-black text-slate-900 shadow-2xs flex items-center gap-1"
          >
            <span>{{ getComponentEmoji(comp.type) }}</span>
            <span>{{ comp.label }}</span>
            <span v-if="getPinForComponent(comp.id)" class="px-1.5 py-0.2 rounded bg-white border border-slate-900 text-[9px] text-indigo-900">
              {{ getPinForComponent(comp.id) }}
            </span>
          </span>
        </div>
      </div>

      <!-- YÜKLENİYOR DURUMU -->
      <div
        v-if="isGeneratingLogic"
        class="relative z-10 my-auto py-12 flex flex-col items-center justify-center text-center gap-3"
      >
        <div class="w-16 h-16 rounded-3xl bg-sky-100 border-2 border-slate-900 flex items-center justify-center text-3xl animate-spin">
          ⚙️
        </div>
        <h3 class="text-base sm:text-lg font-black text-slate-900">
          Yapay Zeka Arduino Kodundan Akış Diyagramını Hazırlıyor...
        </h3>
        <p class="text-xs font-bold text-slate-600 max-w-md">
          Kablolamadaki ({{ nonResistorComponents.map(c => c.label).join(', ') }}) parçalarına ve gerçek koddaki dallara birebir uyan akış şeması oluşturuluyor.
        </p>
      </div>

      <!-- DİNAMİK KATMANLI AKIŞ DİYAGRAMI (Top-Down BFS + Geri Döngü Okları) -->
      <div
        v-else
        class="relative z-10 w-full overflow-x-auto overflow-y-visible py-3 px-1 my-auto"
      >
        <div
          ref="diagramRef"
          class="relative mx-auto"
          :style="{ width: `${graphLayout.width}px`, height: `${graphLayout.height}px` }"
        >
          <!-- SVG OKLAR VE DÖNGÜ BAĞLANTILARI (Mobilde de tam görünür) -->
          <svg
            class="absolute inset-0 pointer-events-none z-10"
            :width="graphLayout.width"
            :height="graphLayout.height"
            :viewBox="`0 0 ${graphLayout.width} ${graphLayout.height}`"
          >
            <defs>
              <marker id="flowArrowDark" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
                <path d="M 0 1.2 L 9 5 L 0 8.8 z" fill="#0f172a" />
              </marker>
              <marker id="flowArrowLoop" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
                <path d="M 0 1.2 L 9 5 L 0 8.8 z" fill="#0284c7" />
              </marker>
            </defs>

            <!-- İleri Bağlantılar -->
            <g v-for="edge in graphLayout.forwardEdges" :key="edge.key">
              <path
                :d="edge.path"
                fill="none"
                :stroke="edge.strokeColor"
                stroke-width="3"
                stroke-linecap="round"
                marker-end="url(#flowArrowDark)"
              />
            </g>

            <!-- Geri Dönen Döngü Bağlantıları (loop()) -->
            <g v-for="edge in graphLayout.backEdges" :key="edge.key">
              <path
                :d="edge.path"
                fill="none"
                stroke="#0284c7"
                stroke-width="2.6"
                stroke-dasharray="6,4"
                stroke-linecap="round"
                marker-end="url(#flowArrowLoop)"
              />
            </g>
          </svg>

          <!-- KENAR ETİKETLERİ OVERLAY (Karar dalları & Tekrarla rozeti) -->
          <div class="absolute inset-0 pointer-events-none z-20">
            <div
              v-for="edge in graphLayout.allLabeledEdges"
              :key="`lbl-${edge.key}`"
              class="absolute -translate-x-1/2 -translate-y-1/2 px-2 py-0.5 rounded-full border-2 border-slate-900 text-[10px] font-black shadow-2xs max-w-[150px] w-max text-center leading-tight"
              :class="edge.badgeClass"
              :style="{ left: `${edge.labelX}px`, top: `${edge.labelY}px` }"
            >
              {{ edge.label }}
            </div>
          </div>

          <!-- DÜĞÜM KARTLARI -->
          <div
            v-for="node in graphLayout.nodes"
            :key="node.id"
            :data-flow-node="node.id"
            class="absolute z-20 rounded-2xl border-[2.5px] border-slate-900 p-2.5 flex flex-col justify-between transition hover:-translate-y-0.5"
            :class="node.style.cardClass"
            :style="{
              left: `${node.x}px`,
              top: `${node.y}px`,
              width: `${node.w}px`,
              minHeight: '84px'
            }"
          >
            <!-- Üst Başlık Satırı (Tip İkonu + Rozet) -->
            <div class="flex items-center justify-between gap-1.5 mb-1.5">
              <div class="flex items-center gap-1.5 min-w-0">
                <span
                  class="w-6 h-6 rounded-full text-white text-xs flex items-center justify-center shrink-0 border border-slate-900 shadow-2xs"
                  :class="node.style.badgeBg"
                >
                  {{ node.style.icon }}
                </span>
                <span class="text-[10px] font-black uppercase tracking-wide text-slate-700 truncate">
                  {{ node.style.title }}
                </span>
              </div>
              <span class="text-[9px] font-black text-slate-400 shrink-0">#{{ node.order }}</span>
            </div>

            <!-- Çocuk Dostu Açıklama Metni -->
            <p class="text-[11.5px] font-black text-slate-900 leading-snug mb-1.5">
              {{ node.metin }}
            </p>

            <!-- Gerçek Netlist Parçaları (WokwiComponentPreview ile) -->
            <div v-if="node.resolvedParts.length > 0" class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-900/10">
              <div
                v-for="part in node.resolvedParts"
                :key="`${node.id}-${part.id}`"
                class="flex items-center gap-1 pr-2 pl-0.5 py-0.5 rounded-xl bg-white/90 border border-slate-900/30 shadow-2xs"
              >
                <div class="w-7 h-7 overflow-hidden flex items-center justify-center shrink-0">
                  <div class="scale-[0.46] origin-center">
                    <WokwiComponentPreview :itemId="mapComponentToPreviewId(part)" />
                  </div>
                </div>
                <span class="text-[9.5px] font-black text-slate-800 max-w-[92px] truncate">
                  {{ part.label }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- GERÇEK DOĞRULAMA VE UYARI BANDI -->
      <div
        :class="[
          'relative z-10 rounded-2xl p-3 border-2 border-slate-900 flex flex-col gap-2 text-xs',
          verificationBannerBg
        ]"
      >
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex items-center gap-2 font-black text-slate-900">
            <span v-if="isGeneratingLogic" class="animate-spin text-base">⚙️</span>
            <span v-else-if="isVerificationHealthy" class="text-base">🛡️</span>
            <span v-else class="text-base">⚠️</span>
            <span v-if="isGeneratingLogic">
              Yapay zeka kablolamaya uygun Arduino kodunu ve akışı doğruluyor...
            </span>
            <span v-else-if="!verification">
              Kablolama ve akış diyagramı özeti hazır.
            </span>
            <span v-else-if="isVerificationHealthy">
              Kablolama ↔ Akış Diyagramı &amp; Arduino Kodu Doğrulandı
              <template v-if="verification.auto_repaired"> (Otomatik Onarıldı)</template>
            </span>
            <span v-else>
              Doğrulama Uyarıları Tespit Edildi — Kontrol Etmeniz Önerilir
            </span>
          </div>

          <div v-if="!isGeneratingLogic && verification" class="flex flex-wrap items-center gap-1.5">
            <span
              class="px-2 py-0.5 rounded-full border border-slate-900 text-[10px] font-black"
              :class="verification.syntax_ok ? 'bg-emerald-200 text-emerald-950' : 'bg-rose-200 text-rose-950'"
            >
              {{ verification.syntax_ok ? '✓ Sözdizimi Geçerli' : '✕ Sözdizimi Hatası' }}
            </span>
            <span
              class="px-2 py-0.5 rounded-full border border-slate-900 text-[10px] font-black"
              :class="verification.pins_matched ? 'bg-amber-200 text-amber-950' : 'bg-orange-200 text-orange-950'"
            >
              {{ verification.pins_matched ? '✓ Pinler Birebir Eşleşti' : '⚠ Pin Uyuşmazlığı' }}
            </span>
            <span
              class="px-2 py-0.5 rounded-full border border-slate-900 text-[10px] font-black"
              :class="verification.flow_complete ? 'bg-sky-200 text-sky-950' : 'bg-rose-200 text-rose-950'"
            >
              {{ verification.flow_complete ? `✓ ${activeDiagram.dugumler.length} Akış Adımı` : '⚠ Akış Eksik' }}
            </span>
          </div>
        </div>

        <!-- Uyarılar Listesi (Varsa gerçek verification.warnings gösterilir) -->
        <div
          v-if="!isGeneratingLogic && verification?.warnings && verification.warnings.length > 0"
          class="flex flex-col gap-1 pt-1.5 border-t border-amber-300/80"
        >
          <span
            v-for="(w, idx) in verification.warnings"
            :key="`warn-${idx}`"
            class="text-[11px] font-bold text-amber-950"
          >
            ⚠️ {{ w }}
          </span>
        </div>

        <div v-if="!isGeneratingLogic && verification?.pin_bindings?.length" class="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-slate-900/10">
          <div class="flex flex-wrap items-center gap-1.5">
            <span class="text-[10px] font-black text-slate-600">Doğrulanan Pinler:</span>
            <span
              v-for="b in verification.pin_bindings"
              :key="`${b.uno_pin}-${b.component_id}`"
              class="px-2 py-0.5 rounded-lg bg-white border border-slate-900 text-[10px] font-black text-slate-900"
            >
              Arduino {{ b.uno_pin }} ➔ {{ b.component_label }} ({{ b.role }})
            </span>
          </div>
        </div>
      </div>

      <!-- ALT KONTROL ÇUBUĞU -->
      <div class="relative z-10 flex flex-col sm:flex-row items-center justify-between gap-3 pt-2 border-t-2 border-slate-100">
        <button
          type="button"
          @click="$emit('open-code-modal')"
          class="px-5 py-2.5 rounded-full bg-[#c084fc] hover:bg-[#b06cf5] active:translate-y-1 active:shadow-none border-2 border-slate-900 shadow-[0_4px_0_#7e22ce] text-slate-950 font-black text-xs transition cursor-pointer flex items-center gap-2"
        >
          <span>&lt;/&gt;</span>
          <span>Perde Arkasındaki Kodu Gör</span>
        </button>

        <div class="relative">
          <button
            type="button"
            @click="$emit('next-page')"
            class="px-8 py-3 rounded-full bg-[#4ade80] hover:bg-[#22c55e] active:translate-y-1 active:shadow-none border-2 border-slate-900 shadow-[0_4px_0_#15803d] text-slate-950 font-black text-sm transition cursor-pointer flex items-center gap-2"
          >
            <span>4. Çalıştırmaya Geç</span>
            <span class="text-base">➔</span>
          </button>
        </div>
      </div>

    </div>

  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import WokwiComponentPreview from './WokwiComponentPreview.vue';
import type {
  AkisAdimi,
  AkisDiyagrami,
  AkisDugumTipi,
  CircuitNetlist,
  NetlistComponent,
  LogicVerificationReport
} from '../types/project';

const props = defineProps<{
  projectName?: string;
  netlist?: CircuitNetlist;
  akisDiyagrami?: AkisDiyagrami | null;
  akisAdimi?: AkisAdimi | null;
  arduinoKodu?: string;
  isGeneratingLogic?: boolean;
  verification?: LogicVerificationReport;
}>();

defineEmits<{
  (e: 'next-page'): void;
  (e: 'prev-page'): void;
  (e: 'open-code-modal'): void;
}>();

const nonResistorComponents = computed<NetlistComponent[]>(() => {
  return (props.netlist?.components || []).filter(c => c.type !== 'wokwi-resistor');
});

const compMap = computed(() => {
  const m = new Map<string, NetlistComponent>();
  for (const c of props.netlist?.components || []) {
    m.set(c.id, c);
  }
  return m;
});

// Geriye uyumluluk adaptörü: Eski 4 alanlı akis_adimlari varsa dinamik AkisDiyagrami'na çevirir
const activeDiagram = computed<AkisDiyagrami>(() => {
  if (props.akisDiyagrami && props.akisDiyagrami.dugumler && props.akisDiyagrami.dugumler.length > 0) {
    return props.akisDiyagrami;
  }
  if (props.akisAdimi) {
    const legacy = props.akisAdimi;
    const allIds = nonResistorComponents.value.map(c => c.id);
    return {
      dugumler: [
        { id: 'n1', tip: 'baslangic', metin: 'Arduino açılır ve devre başlar', parcalar: [] },
        { id: 'n2', tip: 'oku', metin: legacy.gozlemle || 'Sensör verisini oku', parcalar: allIds.slice(0, 2) },
        { id: 'n3', tip: 'karar', metin: legacy.karar_ver || 'Koşul sağlandı mı?', parcalar: [] },
        { id: 'n4', tip: 'eylem', metin: legacy.evet_sonucu || 'Aktif et', parcalar: allIds.slice(0, 2) },
        { id: 'n5', tip: 'eylem', metin: legacy.hayir_sonucu || 'Bekle', parcalar: [] }
      ],
      baglantilar: [
        { kaynak: 'n1', hedef: 'n2', etiket: null },
        { kaynak: 'n2', hedef: 'n3', etiket: null },
        { kaynak: 'n3', hedef: 'n4', etiket: 'Evet' },
        { kaynak: 'n3', hedef: 'n5', etiket: 'Hayır' },
        { kaynak: 'n4', hedef: 'n2', etiket: 'Tekrarla' },
        { kaynak: 'n5', hedef: 'n2', etiket: 'Tekrarla' }
      ]
    };
  }
  return {
    dugumler: [
      { id: 'n1', tip: 'baslangic', metin: 'Proje oluşturulduğunda akış burada görünecek', parcalar: [] }
    ],
    baglantilar: []
  };
});

interface NodeVisualStyle {
  icon: string;
  title: string;
  badgeBg: string;
  cardClass: string;
}

function getNodeStyle(tip: AkisDugumTipi): NodeVisualStyle {
  switch ((tip || '').toLowerCase()) {
    case 'baslangic':
      return {
        icon: '🚀',
        title: 'Başlangıç',
        badgeBg: 'bg-indigo-600',
        cardClass: 'bg-indigo-50/95 shadow-[0_4px_0_#312e81]'
      };
    case 'kurulum':
      return {
        icon: '⚙️',
        title: 'Kurulum',
        badgeBg: 'bg-violet-600',
        cardClass: 'bg-violet-50/95 shadow-[0_4px_0_#4c1d95]'
      };
    case 'oku':
      return {
        icon: '👁️',
        title: 'Oku / Algıla',
        badgeBg: 'bg-sky-600',
        cardClass: 'bg-sky-50/95 shadow-[0_4px_0_#0369a1]'
      };
    case 'karar':
      return {
        icon: '🤔',
        title: 'Karar Ver',
        badgeBg: 'bg-amber-500',
        cardClass: 'bg-amber-50/95 shadow-[0_4px_0_#b45309]'
      };
    case 'eylem':
      return {
        icon: '⚡',
        title: 'Eylem',
        badgeBg: 'bg-emerald-600',
        cardClass: 'bg-emerald-50/95 shadow-[0_4px_0_#065f46]'
      };
    case 'bekle':
      return {
        icon: '⏱️',
        title: 'Bekle',
        badgeBg: 'bg-orange-500',
        cardClass: 'bg-orange-50/95 shadow-[0_4px_0_#9a3412]'
      };
    case 'dongu':
      return {
        icon: '🔄',
        title: 'Döngü',
        badgeBg: 'bg-cyan-600',
        cardClass: 'bg-cyan-50/95 shadow-[0_4px_0_#155e75]'
      };
    case 'bitis':
      return {
        icon: '🏁',
        title: 'Bitiş',
        badgeBg: 'bg-slate-600',
        cardClass: 'bg-slate-100 shadow-[0_4px_0_#334155]'
      };
    default:
      return {
        icon: '🧩',
        title: 'Adım',
        badgeBg: 'bg-slate-600',
        cardClass: 'bg-white shadow-[0_4px_0_#0f172a]'
      };
  }
}

function getEdgeBadgeStyle(label: string, isBack: boolean): { badgeClass: string; strokeColor: string } {
  if (isBack) {
    return { badgeClass: 'bg-sky-200 text-sky-950', strokeColor: '#0284c7' };
  }
  const l = label.toLowerCase();
  if (l === 'evet' || l.includes('doğru')) {
    return { badgeClass: 'bg-emerald-200 text-emerald-950', strokeColor: '#16a34a' };
  }
  if (l === 'hayır' || l === 'hayir' || l.includes('yanlış') || l.includes('dur')) {
    return { badgeClass: 'bg-rose-200 text-rose-950', strokeColor: '#e11d48' };
  }
  return { badgeClass: 'bg-amber-200 text-amber-950', strokeColor: '#0f172a' };
}

// ---------------------------------------------------------------------------
// Katmanlı (Sugiyama benzeri) Grafik Yerleşimi
// 1) Gerçek döngüler (loop() geri dönüşleri) DFS ile ayrılır, sağdaki raydan çizilir.
// 2) Kalan bağlantılarla her düğüm "en uzun yol" katmanına yerleşir; böylece ileri
//    giden her ok en az bir satır aşağı iner (aynı satıra düşen birleşme olmaz).
// 3) Birden fazla satır atlayan oklar için ara satırlara görünmez "şerit" (dummy)
//    noktaları eklenir; ok, kartların arasından bu şeritlerden geçer, kart altından değil.
// 4) Kart yükseklikleri ekranda ölçülür (ResizeObserver); tahmin sadece ilk karede kullanılır.
// ---------------------------------------------------------------------------
const diagramRef = ref<HTMLElement | null>(null);
const measuredHeights = ref<Record<string, number>>({});
let cardResizeObserver: ResizeObserver | null = null;

function measureCardHeights() {
  const root = diagramRef.value;
  if (!root) return;
  const next: Record<string, number> = { ...measuredHeights.value };
  let changed = false;
  root.querySelectorAll<HTMLElement>('[data-flow-node]').forEach(el => {
    const id = el.dataset.flowNode;
    if (!id) return;
    const h = Math.ceil(el.offsetHeight);
    if (h > 0 && Math.abs((next[id] || 0) - h) > 1) {
      next[id] = h;
      changed = true;
    }
  });
  if (changed) measuredHeights.value = next;
}

function observeCards() {
  cardResizeObserver?.disconnect();
  const root = diagramRef.value;
  if (!root) return;
  if (typeof ResizeObserver !== 'undefined') {
    cardResizeObserver = new ResizeObserver(() => measureCardHeights());
    root.querySelectorAll<HTMLElement>('[data-flow-node]').forEach(el => cardResizeObserver!.observe(el));
  }
  measureCardHeights();
}

onBeforeUnmount(() => cardResizeObserver?.disconnect());

// Ortogonal çizgiyi köşeleri yuvarlatılmış SVG path'ine çevirir
function roundedPath(pts: Array<[number, number]>, radius = 10): string {
  let d = `M ${pts[0][0]} ${pts[0][1]}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const [x0, y0] = pts[i - 1];
    const [x1, y1] = pts[i];
    const [x2, y2] = pts[i + 1];
    const d1 = Math.hypot(x1 - x0, y1 - y0) || 1;
    const d2 = Math.hypot(x2 - x1, y2 - y1) || 1;
    const r = Math.min(radius, d1 / 2, d2 / 2);
    const ax = x1 + ((x0 - x1) * r) / d1;
    const ay = y1 + ((y0 - y1) * r) / d1;
    const bx = x1 + ((x2 - x1) * r) / d2;
    const by = y1 + ((y2 - y1) * r) / d2;
    d += ` L ${ax} ${ay} Q ${x1} ${y1} ${bx} ${by}`;
  }
  const last = pts[pts.length - 1];
  d += ` L ${last[0]} ${last[1]}`;
  return d;
}

const graphLayout = computed(() => {
  const nodes = activeDiagram.value.dugumler || [];

  if (nodes.length === 0) {
    return { width: 400, height: 120, nodes: [], forwardEdges: [], backEdges: [], allLabeledEdges: [] };
  }

  const NODE_W = 206;
  const DUMMY_W = 16;
  const GAP_X = 26;
  const GAP_Y = 58;
  const PAD_X = 24;
  const PAD_TOP = 30;
  const PAD_BOTTOM = 28;
  const RAIL_GAP = 30;
  const LANE_STEP = 14;
  const RIGHT_PAD = 56;
  const MIN_CARD_H = 84;

  type FlowNode = (typeof nodes)[number];
  const nodeById = new Map<string, FlowNode>(nodes.map(n => [n.id, n]));
  const edges = (activeDiagram.value.baglantilar || []).filter(
    e => nodeById.has(e.kaynak) && nodeById.has(e.hedef)
  );

  // Kart yüksekliği: ölçülen gerçek yükseklik, yoksa (ilk kare) tahmin
  const estimateHeight = (n: FlowNode) => {
    const partCount = (n.parcalar || []).filter(pid => compMap.value.has(pid)).length;
    const textLines = Math.max(1, Math.ceil((n.metin || '').length / 26));
    return 62 + textLines * 16 + partCount * 34;
  };
  const heightOf = (id: string) =>
    Math.max(MIN_CARD_H, measuredHeights.value[id] ?? estimateHeight(nodeById.get(id)!));

  // 1) DÖNGÜ KIRMA: DFS yığınındaki bir düğüme dönen bağlantı gerçek geri dönüştür
  const outEdges = new Map<string, number[]>(nodes.map(n => [n.id, []]));
  const inCount = new Map<string, number>(nodes.map(n => [n.id, 0]));
  edges.forEach((e, i) => {
    outEdges.get(e.kaynak)!.push(i);
    inCount.set(e.hedef, (inCount.get(e.hedef) || 0) + 1);
  });
  const isLoop = edges.map(() => false);
  const visitState = new Map<string, 1 | 2>();
  const visit = (id: string) => {
    visitState.set(id, 1);
    for (const ei of outEdges.get(id)!) {
      const t = edges[ei].hedef;
      const st = visitState.get(t);
      if (st === 1) isLoop[ei] = true;
      else if (!st) visit(t);
    }
    visitState.set(id, 2);
  };
  const dfsStarts = [
    ...nodes.filter(n => (inCount.get(n.id) || 0) === 0),
    ...nodes.filter(n => n.tip === 'baslangic' || n.tip === 'kurulum'),
    ...nodes
  ];
  for (const n of dfsStarts) if (!visitState.has(n.id)) visit(n.id);

  // 2) KATMANLAMA: döngüsüz grafikte en uzun yol (Kahn topolojik sırası)
  const fwdIdx = edges.map((_, i) => i).filter(i => !isLoop[i]);
  const remaining = new Map<string, number>(nodes.map(n => [n.id, 0]));
  fwdIdx.forEach(i => remaining.set(edges[i].hedef, remaining.get(edges[i].hedef)! + 1));
  const layerOf = new Map<string, number>(nodes.map(n => [n.id, 0]));
  const topo: string[] = [];
  const queue = nodes.filter(n => remaining.get(n.id) === 0).map(n => n.id);
  while (queue.length > 0) {
    const id = queue.shift()!;
    topo.push(id);
    for (const ei of outEdges.get(id)!) {
      if (isLoop[ei]) continue;
      const t = edges[ei].hedef;
      layerOf.set(t, Math.max(layerOf.get(t)!, layerOf.get(id)! + 1));
      remaining.set(t, remaining.get(t)! - 1);
      if (remaining.get(t) === 0) queue.push(t);
    }
  }
  // Güvenlik: herhangi bir sebeple sıralanamayan düğüm kalırsa sona ekle
  for (const n of nodes) if (!topo.includes(n.id)) topo.push(n.id);
  const maxLayer = Math.max(0, ...Array.from(layerOf.values()));

  // 3) SATIR ÖĞELERİ: gerçek düğümler + satır atlayan oklar için şerit noktaları
  interface LayoutItem {
    key: string;
    real: boolean;
    w: number;
    layer: number;
    preds: string[];
    succs: string[];
    order: number;
    x: number;
  }
  const items = new Map<string, LayoutItem>();
  const rows: string[][] = Array.from({ length: maxLayer + 1 }, () => []);
  for (const id of topo) {
    const l = layerOf.get(id)!;
    items.set(id, { key: id, real: true, w: NODE_W, layer: l, preds: [], succs: [], order: 0, x: 0 });
    rows[l].push(id);
  }
  const chainOf = new Map<number, string[]>();
  for (const i of fwdIdx) {
    const e = edges[i];
    const ls = layerOf.get(e.kaynak)!;
    const ld = layerOf.get(e.hedef)!;
    const chain = [e.kaynak];
    for (let l = ls + 1; l < ld; l++) {
      const key = `__serit_${i}_${l}`;
      items.set(key, { key, real: false, w: DUMMY_W, layer: l, preds: [], succs: [], order: 0, x: 0 });
      rows[l].push(key);
      chain.push(key);
    }
    chain.push(e.hedef);
    for (let c = 0; c < chain.length - 1; c++) {
      items.get(chain[c])!.succs.push(chain[c + 1]);
      items.get(chain[c + 1])!.preds.push(chain[c]);
    }
    chainOf.set(i, chain);
  }

  // 4) KESİŞİM AZALTMA: komşuların ortalama sırasına göre (barycenter) birkaç tur sırala
  const renumber = (row: string[]) => row.forEach((k, idx) => (items.get(k)!.order = idx));
  rows.forEach(renumber);
  const sortRow = (row: string[], useSuccs: boolean) => {
    const score = new Map<string, number>();
    for (const k of row) {
      const it = items.get(k)!;
      const nb = useSuccs ? it.succs : it.preds;
      score.set(k, nb.length ? nb.reduce((s, n) => s + items.get(n)!.order, 0) / nb.length : it.order);
    }
    row.sort((a, b) => score.get(a)! - score.get(b)! || items.get(a)!.order - items.get(b)!.order);
    renumber(row);
  };
  for (let iter = 0; iter < 4; iter++) {
    for (let l = 1; l < rows.length; l++) sortRow(rows[l], false);
    for (let l = rows.length - 2; l >= 0; l--) sortRow(rows[l], true);
  }

  // 5) X KONUMLARI: her öğe üstündeki bağlı öğelerin ortasına yerleşir, sıra korunur
  const centerOf = (k: string) => items.get(k)!.x + items.get(k)!.w / 2;
  const placeRow = (row: string[], desired: (k: string, packedCenter: number) => number) => {
    const totalW = row.reduce((s, k) => s + items.get(k)!.w, 0) + Math.max(0, row.length - 1) * GAP_X;
    let cursor = -totalW / 2;
    const want = row.map(k => {
      const it = items.get(k)!;
      const packedCenter = cursor + it.w / 2;
      cursor += it.w + GAP_X;
      return desired(k, packedCenter) - it.w / 2;
    });
    const xs = [...want];
    for (let i = 1; i < row.length; i++) {
      xs[i] = Math.max(xs[i], xs[i - 1] + items.get(row[i - 1])!.w + GAP_X);
    }
    const drift = row.length ? row.reduce((s, _, i) => s + (xs[i] - want[i]), 0) / row.length : 0;
    row.forEach((k, i) => (items.get(k)!.x = xs[i] - drift));
  };
  rows.forEach((row, l) =>
    placeRow(row, (k, packed) => {
      if (l === 0) return packed;
      const preds = items.get(k)!.preds;
      return preds.length ? preds.reduce((s, p) => s + centerOf(p), 0) / preds.length : packed;
    })
  );
  let minX = Infinity;
  let maxRight = -Infinity;
  items.forEach(it => {
    minX = Math.min(minX, it.x);
    maxRight = Math.max(maxRight, it.x + it.w);
  });
  const shiftX = PAD_X - minX;
  items.forEach(it => (it.x += shiftX));
  maxRight += shiftX;

  // 6) Y KONUMLARI: satır yüksekliği = satırdaki en uzun kartın ölçülen yüksekliği
  const rowTop: number[] = [];
  const rowBottom: number[] = [];
  let cursorY = PAD_TOP;
  rows.forEach((row, l) => {
    const realHeights = row.filter(k => items.get(k)!.real).map(k => heightOf(k));
    const h = Math.max(40, ...realHeights);
    rowTop[l] = cursorY;
    rowBottom[l] = cursorY + h;
    cursorY += h + GAP_Y;
  });

  interface PlacedNode {
    id: string;
    order: number;
    tip: AkisDugumTipi;
    metin: string;
    x: number;
    y: number;
    w: number;
    h: number;
    level: number;
    style: NodeVisualStyle;
    resolvedParts: NetlistComponent[];
  }
  const placedById = new Map<string, PlacedNode>();
  const placedNodes: PlacedNode[] = topo
    .map(id => {
      const n = nodeById.get(id)!;
      const it = items.get(id)!;
      const p: PlacedNode = {
        id,
        order: 0,
        tip: n.tip,
        metin: n.metin,
        x: it.x,
        y: rowTop[it.layer],
        w: NODE_W,
        h: heightOf(id),
        level: it.layer,
        style: getNodeStyle(n.tip),
        resolvedParts: (n.parcalar || [])
          .map(pid => compMap.value.get(pid))
          .filter((c): c is NetlistComponent => Boolean(c))
      };
      placedById.set(id, p);
      return p;
    })
    .sort((a, b) => a.level - b.level || a.x - b.x);
  placedNodes.forEach((p, i) => (p.order = i + 1));

  interface DrawnEdge {
    key: string;
    path: string;
    label: string;
    labelX: number;
    labelY: number;
    badgeClass: string;
    strokeColor: string;
  }
  const forwardEdges: DrawnEdge[] = [];
  const backEdges: DrawnEdge[] = [];

  // Çıkış/giriş noktaları: bir kartın birden fazla oku varsa alt/üst kenara yayılır
  const spreadPorts = (list: Array<{ edge: number; towardX: number }>, node: PlacedNode) => {
    const ports = new Map<number, number>();
    list
      .sort((a, b) => a.towardX - b.towardX)
      .forEach((entry, k) => ports.set(entry.edge, node.x + (node.w * (k + 1)) / (list.length + 1)));
    return ports;
  };
  const outPort = new Map<number, number>();
  const inPort = new Map<number, number>();
  for (const p of placedNodes) {
    const outs = fwdIdx
      .filter(i => edges[i].kaynak === p.id)
      .map(i => ({ edge: i, towardX: centerOf(chainOf.get(i)![1]) }));
    spreadPorts(outs, p).forEach((x, i) => outPort.set(i, x));
    const ins = fwdIdx
      .filter(i => edges[i].hedef === p.id)
      .map(i => {
        const chain = chainOf.get(i)!;
        return { edge: i, towardX: centerOf(chain[chain.length - 2]) };
      });
    spreadPorts(ins, p).forEach((x, i) => inPort.set(i, x));
  }

  // İLERİ OKLAR: kartın altından satır boşluğuna iner, satırlar arasında S eğrisiyle
  // geçer, atlanan satırları şerit noktasından dikey keser, hedefin üstüne girer.
  const labeledOutCount = new Map<string, number>();
  for (const i of fwdIdx) {
    const e = edges[i];
    const chain = chainOf.get(i)!;
    const src = placedById.get(e.kaynak)!;
    const label = (e.etiket || '').trim();
    const { badgeClass, strokeColor } = getEdgeBadgeStyle(label, false);

    let px = outPort.get(i)!;
    let py = src.y + src.h;
    let d = `M ${px} ${py}`;
    if (rowBottom[src.level] > py + 0.5) {
      d += ` L ${px} ${rowBottom[src.level]}`;
      py = rowBottom[src.level];
    }
    const firstGap = { x1: px, y1: py, x2: 0, y2: 0 };
    for (let c = 1; c < chain.length; c++) {
      const it = items.get(chain[c])!;
      const isEnd = c === chain.length - 1;
      const tx = isEnd ? inPort.get(i)! : centerOf(chain[c]);
      const ty = rowTop[it.layer];
      const my = (py + ty) / 2;
      d += px === tx ? ` L ${tx} ${ty}` : ` C ${px} ${my}, ${tx} ${my}, ${tx} ${ty}`;
      if (c === 1) {
        firstGap.x2 = tx;
        firstGap.y2 = ty;
      }
      px = tx;
      py = ty;
      if (!isEnd) {
        d += ` L ${px} ${rowBottom[it.layer]}`;
        py = rowBottom[it.layer];
      }
    }

    // Dal etiketi: ilk satır boşluğundaki eğrinin 3/4'ünde (dalların birbirinden en çok
    // ayrıldığı yer). Aynı karttan çıkan etiketler yine de yakınsa sırayla biraz yukarı alınır.
    const nth = labeledOutCount.get(src.id) || 0;
    if (label) labeledOutCount.set(src.id, nth + 1);
    forwardEdges.push({
      key: `f-${i}-${e.kaynak}-${e.hedef}`,
      path: d,
      label,
      labelX: 0.15625 * firstGap.x1 + 0.84375 * firstGap.x2,
      labelY: 0.296875 * firstGap.y1 + 0.703125 * firstGap.y2 - (nth % 2 === 0 ? 0 : 16),
      badgeClass,
      strokeColor
    });
  }

  // GERİ DÖNÜŞ (DÖNGÜ) OKLARI: sağdaki raydan; aynı satırda sağda kart varsa kartın
  // yanından değil, satırlar arasındaki boşluktan dolaşır.
  const hasRealToRight = (p: PlacedNode) =>
    rows[p.level].some(k => k !== p.id && items.get(k)!.real && items.get(k)!.x > p.x);
  const railBase = maxRight + RAIL_GAP;
  const RAIL_LABEL_GAP = 28;
  const railSpans = new Map<string, number>(); // döngü anahtarı -> ray çizgisinin alt ucu (y)
  let maxY = cursorY - GAP_Y + PAD_BOTTOM;
  let lane = 0;
  edges.forEach((e, i) => {
    if (!isLoop[i]) return;
    const src = placedById.get(e.kaynak)!;
    const dst = placedById.get(e.hedef)!;
    const railX = railBase + lane * LANE_STEP;
    const label = (e.etiket || '').trim();
    const { badgeClass, strokeColor } = getEdgeBadgeStyle(label, true);
    const pts: Array<[number, number]> = [];

    let exitY: number;
    if (!hasRealToRight(src)) {
      exitY = src.y + Math.min(src.h / 2, 40) + lane * 6;
      pts.push([src.x + src.w, exitY], [railX, exitY]);
    } else {
      const ex = src.x + src.w - 16 - lane * 6;
      exitY = rowBottom[src.level] + 14 + lane * 6;
      pts.push([ex, src.y + src.h], [ex, exitY], [railX, exitY]);
    }

    let entryY: number;
    if (!hasRealToRight(dst)) {
      entryY = dst.y + Math.min(dst.h / 2, 40) - lane * 6;
      if (dst.id === src.id) entryY = Math.max(dst.y + 10, exitY - 22);
      pts.push([railX, entryY], [dst.x + dst.w, entryY]);
    } else {
      const tx = dst.x + dst.w - 16 - lane * 6;
      entryY = Math.max(6, rowTop[dst.level] - 14 - lane * 6);
      pts.push([railX, entryY], [tx, entryY], [tx, dst.y]);
    }
    maxY = Math.max(maxY, exitY + 14);

    const key = `b-${i}-${e.kaynak}-${e.hedef}`;
    railSpans.set(key, Math.max(exitY, entryY));
    backEdges.push({
      key,
      path: roundedPath(pts),
      label: label || (lane === 0 ? '🔄 Tekrarla' : ''),
      labelX: railX,
      labelY: (exitY + entryY) / 2,
      badgeClass,
      strokeColor
    });
    lane += 1;
  });

  // Döngü etiketleri yan yana şeritlerde durduğu için üst üste binebilir (ör. eski biçimdeki
  // iki "Tekrarla"): yukarıdan aşağı sırala, çok yaklaşanı kendi ray çizgisi üzerinde aşağı kaydır.
  const railLabels = backEdges.filter(b => b.label).sort((a, b) => a.labelY - b.labelY);
  for (let k = 1; k < railLabels.length; k++) {
    const minY = railLabels[k - 1].labelY + RAIL_LABEL_GAP;
    if (railLabels[k].labelY < minY) {
      railLabels[k].labelY = Math.min(minY, railSpans.get(railLabels[k].key)! - 12);
    }
  }

  const railRight = lane > 0 ? railBase + (lane - 1) * LANE_STEP + RIGHT_PAD : maxRight + PAD_X;
  const totalWidth = Math.max(460, Math.ceil(railRight));
  const totalHeight = Math.max(180, Math.ceil(maxY));

  const allLabeledEdges = [...forwardEdges, ...backEdges].filter(e => Boolean(e.label));

  return {
    width: totalWidth,
    height: totalHeight,
    nodes: placedNodes,
    forwardEdges,
    backEdges,
    allLabeledEdges
  };
});

// Diyagram ekrandan genişse (ör. telefonda) yatay kaydırmayı ilk adıma ortala;
// yoksa ilk kart görünür alanın dışında kalıp ekran boş görünebiliyor.
function centerOnFirstNode() {
  const scroller = diagramRef.value?.parentElement;
  const first = graphLayout.value.nodes[0];
  if (!scroller || !first || scroller.scrollWidth <= scroller.clientWidth) return;
  scroller.scrollLeft = Math.max(0, first.x + first.w / 2 - scroller.clientWidth / 2);
}

// Yeni diyagram çizildiğinde kartların gerçek yüksekliklerini ölç (yerleşim buna göre düzelir)
watch(
  () => [diagramRef.value, graphLayout.value.nodes.map(n => n.id).join('|')],
  () => {
    observeCards();
    centerOnFirstNode();
  },
  { flush: 'post' }
);

const isVerificationHealthy = computed(() => {
  if (!props.verification) return true;
  const hasWarnings = (props.verification.warnings?.length || 0) > 0;
  return props.verification.is_valid && props.verification.syntax_ok && props.verification.pins_matched && !hasWarnings;
});

const verificationBannerBg = computed(() => {
  if (props.isGeneratingLogic) return 'bg-sky-50';
  if (!props.verification) return 'bg-slate-50';
  if (!props.verification.is_valid || !props.verification.syntax_ok) return 'bg-rose-50';
  if (!props.verification.pins_matched || (props.verification.warnings?.length || 0) > 0) return 'bg-amber-50';
  return 'bg-emerald-50';
});

function getPinForComponent(compId: string): string {
  const bindings = props.verification?.pin_bindings || [];
  const matched = bindings.filter(b => b.component_id === compId).map(b => b.uno_pin);
  return matched.join('/');
}

function getComponentEmoji(type: string): string {
  if (type === 'wokwi-led' || type === 'wokwi-rgb-led') return '💡';
  if (type === 'wokwi-buzzer') return '🔊';
  if (type === 'wokwi-servo') return '🦾';
  if (type === 'wokwi-hc-sr04') return '🦇';
  if (type === 'wokwi-pushbutton') return '🔘';
  if (type === 'wokwi-potentiometer') return '🎛️';
  if (type.includes('photoresistor')) return '☀️';
  if (type.includes('hc-05') || type.includes('hc-06')) return '📶';
  if (type.includes('l293') || type.includes('l298')) return '🚗';
  if (type.includes('dc-motor')) return '⚙️';
  if (type.includes('lcd') || type.includes('ssd1306')) return '📺';
  if (type.includes('relay')) return '🔌';
  return '🧩';
}

function mapComponentToPreviewId(comp: NetlistComponent): string {
  const t = comp.type;
  if (t === 'wokwi-led') {
    const color = String(comp.props?.color || 'red').toLowerCase();
    if (color === 'green') return 'LED_GREEN';
    if (color === 'yellow') return 'LED_YELLOW';
    if (color === 'blue') return 'LED_BLUE';
    return 'LED_RED';
  }
  if (t === 'wokwi-rgb-led') return 'LED_RGB';
  if (t === 'wokwi-photoresistor') return 'LDR_DISCRETE';
  if (t === 'wokwi-photoresistor-sensor') return 'LDR_MODULE';
  if (t === 'wokwi-buzzer') return 'BUZZER';
  if (t === 'wokwi-servo') return 'SERVO_SG90';
  if (t === 'wokwi-pushbutton') return 'PUSH_BUTTON';
  if (t === 'wokwi-hc-sr04') return 'HCSR04';
  if (t === 'wokwi-potentiometer') return 'POTENTIOMETER';
  if (t === 'wokwi-hc-05' || t === 'wokwi-hc-06') return 'BLUETOOTH_HC05';
  if (t === 'wokwi-l293d' || t === 'wokwi-l298n') return 'MOTOR_DRIVER_L293D';
  if (t === 'wokwi-dc-motor') return 'DC_MOTOR_5V';
  if (t === 'wokwi-relay-module') return 'RELAY_MODULE';
  if (t === 'wokwi-lcd1602') return 'LCD_1602';
  if (t === 'wokwi-ssd1306') return 'OLED_SSD1306';
  if (t === 'wokwi-dht22') return 'DHT22';
  if (t === 'wokwi-pir-motion-sensor') return 'PIR_SENSOR';
  if (t === 'wokwi-analog-joystick') return 'JOYSTICK';
  return 'ARDUINO_UNO';
}
</script>
