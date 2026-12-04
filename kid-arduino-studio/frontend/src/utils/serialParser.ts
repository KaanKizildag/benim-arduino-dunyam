/**
 * Serial Monitor satırlarını sayısal kanallara ayrıştıran yardımcılar.
 *
 * Desteklenen yazım biçimleri (Arduino tarafında önerilen biçim ilk sıradadır):
 *   Isik Degeri: 420                 → { "Isik Degeri": 420 }
 *   Isik Degeri = 420                → { "Isik Degeri": 420 }
 *   LDR: 420, Mesafe: 15             → { "LDR": 420, "Mesafe": 15 }
 *   Sol Isik: 700 | Sag Isik: 300    → { "Sol Isik": 700, "Sag Isik": 300 }
 *   420                              → { "Deger": 420 } (etiketsiz tek sayı)
 *
 * Etiketler en fazla 4 kelimeden oluşabilir; kelimeler boşlukla ayrılır.
 * Birden fazla değer aynı satırdaysa virgül, noktalı virgül veya | ile ayrılmalıdır.
 */

/** Etiketsiz tek sayı satırları için kullanılan varsayılan kanal adı. */
export const DEFAULT_CHANNEL_NAME = 'Deger';

const MAX_LABEL_WORDS = 4;

// Etiket bir harfle başlar, kelime ortasından başlamaz (lookbehind), en fazla
// MAX_LABEL_WORDS kelime içerir. Ardından ":" veya "=" ve bir sayı gelir.
const PAIR_REGEX = new RegExp(
  String.raw`(?<![\p{L}\p{N}_])(\p{L}[\p{L}\p{N}_]*(?:[ \t]+[\p{L}\p{N}_]+){0,${MAX_LABEL_WORDS - 1}})\s*[:=]\s*(-?\d+(?:\.\d+)?)`,
  'gu'
);

const LONE_NUMBER_REGEX = /^-?\d+(?:\.\d+)?$/;

// Yalnızca etiketten oluşan satır: "Isik Degeri:" (değer bir sonraki satırda gelir)
const LABEL_ONLY_REGEX = new RegExp(
  String.raw`^(\p{L}[\p{L}\p{N}_]*(?:[ \t]+[\p{L}\p{N}_]+){0,${MAX_LABEL_WORDS - 1}})\s*[:=]\s*$`,
  'u'
);

/** Etiketteki fazla boşlukları tek boşluğa indirir. */
export function normalizeChannelLabel(label: string): string {
  return label.replace(/\s+/g, ' ').trim();
}

/**
 * Bir Serial Monitor satırındaki `Etiket: Değer`, `Etiket = Değer` çiftlerini
 * veya etiketsiz tek sayıyı ayrıştırır.
 *
 * @param fallbackLabel Satır yalnızca bir sayıysa kullanılacak kanal adı
 *   (örn. bir önceki satırda yalnızca "Isik Degeri:" yazdırıldıysa).
 */
export function parseChannelsFromText(
  lineText: string,
  fallbackLabel: string = DEFAULT_CHANNEL_NAME
): Record<string, number> {
  const result: Record<string, number> = {};

  PAIR_REGEX.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = PAIR_REGEX.exec(lineText)) !== null) {
    const label = normalizeChannelLabel(match[1] ?? '');
    if (label && match[2] !== undefined) {
      result[label] = Number(match[2]);
    }
  }

  if (Object.keys(result).length === 0) {
    const trimmed = lineText.trim();
    if (LONE_NUMBER_REGEX.test(trimmed)) {
      result[normalizeChannelLabel(fallbackLabel) || DEFAULT_CHANNEL_NAME] = Number(trimmed);
    }
  }
  return result;
}

/**
 * Satır yalnızca bir etiketse ("Isik Degeri:") etiketi döndürür, değilse null.
 * `Serial.println("Isik Degeri:"); Serial.println(deger);` gibi iki satıra
 * bölünmüş yazımları birleştirmek için kullanılır.
 */
export function parseLabelOnlyLine(lineText: string): string | null {
  const match = LABEL_ONLY_REGEX.exec(lineText.trim());
  return match?.[1] ? normalizeChannelLabel(match[1]) : null;
}
