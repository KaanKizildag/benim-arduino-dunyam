/**
 * Kid Arduino Studio - Doğrudan Tarayıcıdan Arduino Uno (STK500v1 / Optiboot) Yükleyicisi
 *
 * Sunucuda derlenen Intel HEX ikili kodunu Web Serial API üzerinden doğrudan
 * kullanıcının bilgisayarına bağlı Arduino Uno (ATmega328P / CH340 / 16U2) kartına yazar.
 * Sunucuda USB bağlantısı gerekmez; istemci tarayıcısı kartı doğrudan programlar.
 */

export interface ParsedHex {
  data: Uint8Array;
  startAddress: number;
  endAddress: number;
}

export type FlashProgressCallback = (current: number, total: number, percent: number) => void;
export type FlashLogCallback = (message: string) => void;

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/**
 * Intel HEX formatındaki metni bayt dizisine dönüştürür.
 */
export function parseIntelHex(hexString: string): ParsedHex {
  const maxFlashSize = 32768; // Arduino Uno (ATmega328P) 32KB
  const buffer = new Uint8Array(maxFlashSize);
  buffer.fill(0xff); // Silinmiş flash varsayılanı 0xFF

  let startAddress = maxFlashSize;
  let endAddress = 0;
  let baseAddress = 0;

  const lines = hexString.split(/\r?\n/);
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed.startsWith(':')) continue;

    const byteCount = parseInt(trimmed.substring(1, 3), 16);
    const address = parseInt(trimmed.substring(3, 7), 16) + baseAddress;
    const recordType = parseInt(trimmed.substring(7, 9), 16);

    if (recordType === 0) {
      for (let i = 0; i < byteCount; i++) {
        const byteVal = parseInt(trimmed.substring(9 + i * 2, 11 + i * 2), 16);
        const targetAddr = address + i;
        if (targetAddr < maxFlashSize) {
          buffer[targetAddr] = byteVal;
          if (targetAddr < startAddress) startAddress = targetAddr;
          if (targetAddr + 1 > endAddress) endAddress = targetAddr + 1;
        }
      }
    } else if (recordType === 1) {
      break;
    } else if (recordType === 2) {
      baseAddress = parseInt(trimmed.substring(9, 13), 16) << 4;
    } else if (recordType === 4) {
      baseAddress = parseInt(trimmed.substring(9, 13), 16) << 16;
    }
  }

  if (startAddress > endAddress) {
    startAddress = 0;
    endAddress = 0;
  }

  return { data: buffer, startAddress, endAddress };
}

/**
 * STK500v1 Protokol İletişim Yöneticisi
 *
 * Web Serial API'de eski sketch farklı baud hızında (örn. 9600 baud) veri basarken
 * port 115200 baud ile açıldığında FramingError / BreakError / BufferOverrunError
 * oluşur ve mevcut `port.readable` akışını sonlandırır.
 * Bu sınıf hata sonrası kilidi bırakıp yeni `port.readable` akışına otomatik yeniden
 * bağlanır; böylece eski sketch'in seri çıktısı yüklemeyi asla kilitlemez.
 */
class Stk500Communicator {
  private port: any;
  private activeReader: ReadableStreamDefaultReader<Uint8Array> | null = null;
  private writer: WritableStreamDefaultWriter<Uint8Array>;
  private buffer: number[] = [];
  private waiters: Array<() => void> = [];
  private closed = false;
  private pumpPromise: Promise<void>;

  constructor(port: any) {
    this.port = port;
    this.writer = port.writable.getWriter();
    this.pumpPromise = this.pump();
  }

  private wakeWaiters(): void {
    const pending = this.waiters.splice(0);
    for (const wake of pending) wake();
  }

  private async pump(): Promise<void> {
    while (!this.closed && this.port.readable) {
      let reader: ReadableStreamDefaultReader<Uint8Array> | null = null;
      try {
        const currentReader: ReadableStreamDefaultReader<Uint8Array> = this.port.readable.getReader();
        reader = currentReader;
        this.activeReader = currentReader;

        while (!this.closed) {
          const { value, done } = await currentReader.read();
          if (done) break;
          if (value && value.length > 0) {
            for (let i = 0; i < value.length; i++) {
              this.buffer.push(value[i]!);
            }
            if (this.buffer.length > 8192) {
              this.buffer.splice(0, this.buffer.length - 4096);
            }
            this.wakeWaiters();
          }
        }
      } catch (err: any) {
        if (this.closed) break;
        // FramingError / BreakError / BufferOverrunError / ParityError kurtarılabilir akış hatalarıdır:
        // kilidi bırakıp döngünün bir sonraki adımında yeni port.readable akışına bağlan.
        const errName = String(err?.name || '');
        const isRecoverable =
          errName === 'NetworkError' ||
          errName === 'FramingError' ||
          errName === 'BreakError' ||
          errName === 'ParityError' ||
          errName === 'BufferOverrunError' ||
          String(err?.message || '').toLowerCase().includes('framing') ||
          String(err?.message || '').toLowerCase().includes('break') ||
          String(err?.message || '').toLowerCase().includes('overrun') ||
          String(err?.message || '').toLowerCase().includes('parity');

        if (!isRecoverable) {
          console.warn('[Flasher] Okuma akışı beklenmeyen hata ile durdu:', err);
          break;
        }
        await sleep(5);
      } finally {
        if (reader) {
          try {
            reader.releaseLock();
          } catch {}
        }
        if (this.activeReader === reader) {
          this.activeReader = null;
        }
      }
    }

    this.closed = true;
    this.wakeWaiters();
  }

  flushInput(): void {
    this.buffer.length = 0;
  }

  peekBufferHex(maxBytes = 16): string {
    return this.buffer
      .slice(0, maxBytes)
      .map((b) => '0x' + b.toString(16).padStart(2, '0'))
      .join(' ');
  }

  async send(bytes: number[] | Uint8Array): Promise<void> {
    const data = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    await this.writer.write(data);
  }

  async readByte(timeoutMs = 1200): Promise<number> {
    if (this.buffer.length > 0) {
      return this.buffer.shift()!;
    }
    const deadline = Date.now() + timeoutMs;
    while (this.buffer.length === 0) {
      if (this.closed) {
        throw new Error('Seri port akışı kapandı.');
      }
      const remaining = deadline - Date.now();
      if (remaining <= 0) {
        throw new Error('Zaman aşımı: Arduino bootloader yanıt vermedi.');
      }
      await new Promise<void>((resolve) => {
        let settled = false;
        const done = () => {
          if (settled) return;
          settled = true;
          clearTimeout(timer);
          resolve();
        };
        const timer = setTimeout(() => {
          const idx = this.waiters.indexOf(done);
          if (idx >= 0) this.waiters.splice(idx, 1);
          done();
        }, remaining);
        this.waiters.push(done);
      });
    }
    return this.buffer.shift()!;
  }

  /**
   * STK500 senkronizasyon onay baytlarını ([0x14, 0x10] -> STK_INSYNC, STK_OK) bekler.
   */
  async expectSync(timeoutMs = 1000): Promise<boolean> {
    const deadline = Date.now() + timeoutMs;
    let last = -1;
    while (Date.now() < deadline) {
      const remaining = deadline - Date.now();
      if (remaining <= 0) break;
      try {
        const b = await this.readByte(Math.min(200, remaining));
        if (last === 0x14 && b === 0x10) {
          return true;
        }
        last = b;
      } catch {
        return false;
      }
    }
    return false;
  }

  async release(): Promise<void> {
    this.closed = true;
    try {
      this.writer.releaseLock();
    } catch {}
    if (this.activeReader) {
      try {
        await this.activeReader.cancel();
      } catch {}
    }
    try {
      await this.pumpPromise;
    } catch {}
  }
}

interface FlashAttemptConfig {
  baudRate: number;
  resetPolarity: 'standard' | 'inverted';
  postResetDelayMs: number;
  label: string;
}

/**
 * Arduino Uno donanımsal RESET darbesi:
 * - standard (avrdude): DTR/RTS = false (250ms) -> DTR/RTS = true (HIGH -> LOW düşen kenar)
 * - inverted (bazı dönüştürücüler): DTR/RTS = true (250ms) -> DTR/RTS = false
 */
async function pulseReset(
  port: any,
  comm: Stk500Communicator,
  polarity: 'standard' | 'inverted',
  postResetDelayMs: number
): Promise<void> {
  const firstLevel = polarity === 'standard' ? false : true;
  const secondLevel = !firstLevel;

  await port.setSignals({ dataTerminalReady: firstLevel, requestToSend: firstLevel });
  await sleep(250);
  comm.flushInput();

  await port.setSignals({ dataTerminalReady: secondLevel, requestToSend: secondLevel });
  await sleep(postResetDelayMs);
  comm.flushInput();
}

/**
 * Tek bir baud rate + reset stratejisi ile STK500 yüklemesini dener.
 */
async function tryFlashWithConfig(
  port: any,
  cfg: FlashAttemptConfig,
  parsed: ParsedHex,
  onProgress?: FlashProgressCallback,
  onLog?: FlashLogCallback
): Promise<boolean> {
  // 1. Port açıksa kapat
  if (port.readable || port.writable) {
    try {
      await port.close();
    } catch (e) {
      console.warn(`[Flasher] Önceden açık portu kapatma (${cfg.label}):`, e);
    }
    await sleep(120);
  }

  // 2. Portu belirtilen baud hızında aç
  try {
    await port.open({ baudRate: cfg.baudRate, bufferSize: 4096 });
  } catch (err: any) {
    console.warn(`[Flasher] Port ${cfg.label} ile açılamadı:`, err);
    onLog?.(`[FLASHER] ${cfg.label} portu açılamadı: ${err?.message || err}`);
    return false;
  }

  const comm = new Stk500Communicator(port);

  try {
    // 3. Donanımsal RESET darbesi uygula ve eski sketch verilerini temizle
    await pulseReset(port, comm, cfg.resetPolarity, cfg.postResetDelayMs);

    // 4. Bootloader senkronizasyonu (0x30 = STK_GET_SYNC, 0x20 = CRC_EOP)
    // Optiboot açılış LED yanıp sönme penceresini bozmamak için her deneme arasında 120ms bekle.
    let synced = false;
    for (let attempt = 0; attempt < 12; attempt++) {
      comm.flushInput();
      await comm.send([0x30, 0x20]);
      if (await comm.expectSync(180)) {
        // İkinci kez doğrulayarak eski sketch verisi değil gerçek Optiboot yanıtı olduğundan emin ol
        await sleep(30);
        comm.flushInput();
        await comm.send([0x30, 0x20]);
        if (await comm.expectSync(300)) {
          synced = true;
          break;
        }
      }
      await sleep(60);
    }

    if (!synced) {
      const sample = comm.peekBufferHex(8);
      console.warn(`[Flasher] ${cfg.label} senkronizasyon başarısız. Son tampon: ${sample || 'boş'}`);
      return false;
    }

    onLog?.(`[FLASHER] Bootloader senkronize edildi (${cfg.label}) ✓`);

    // 5. Programlama Moduna Gir (0x50 = STK_ENTER_PROGMODE, 0x20 = CRC_EOP)
    comm.flushInput();
    await comm.send([0x50, 0x20]);
    const progOk = await comm.expectSync(600);
    if (!progOk) {
      return false;
    }

    // 6. Flash Sayfalarını Yaz (Optiboot ATmega328P sayfa boyutu = 128 bayt)
    const pageSize = 128;
    const totalPages = Math.ceil(parsed.endAddress / pageSize);

    for (let page = 0; page < totalPages; page++) {
      const pageAddr = page * pageSize;
      const wordAddr = Math.floor(pageAddr / 2);

      // A. Adres Yükle (0x55 = STK_LOAD_ADDRESS, low, high, 0x20)
      const addrLow = wordAddr & 0xff;
      const addrHigh = (wordAddr >> 8) & 0xff;
      await comm.send([0x55, addrLow, addrHigh, 0x20]);
      const addrOk = await comm.expectSync(500);
      if (!addrOk) {
        throw new Error(`Flash adresi yüklenemedi (Sayfa: ${page + 1})`);
      }

      // B. 128 Baytlık Sayfayı Yaz (0x64 = STK_PROG_PAGE, sizeH, sizeL, 'F', ...veri..., 0x20)
      const packet = new Uint8Array(4 + pageSize + 1);
      packet[0] = 0x64;
      packet[1] = 0x00;
      packet[2] = 0x80;
      packet[3] = 0x46;
      packet.set(parsed.data.subarray(pageAddr, pageAddr + pageSize), 4);
      packet[4 + pageSize] = 0x20;

      await comm.send(packet);
      const writeOk = await comm.expectSync(1200);
      if (!writeOk) {
        throw new Error(`Sayfa yazma hatası (Sayfa: ${page + 1}/${totalPages})`);
      }

      if (onProgress) {
        const pct = Math.round(((page + 1) / totalPages) * 100);
        onProgress(page + 1, totalPages, pct);
      }
    }

    // 7. Programlama Modundan Çık (0x51 = STK_LEAVE_PROGMODE, 0x20 = CRC_EOP)
    await comm.send([0x51, 0x20]);
    await comm.expectSync(400);

    return true;
  } finally {
    await comm.release();
    try {
      await port.close();
    } catch {}
  }
}

/**
 * Web Serial portu üzerinden Arduino Uno kartına HEX yüklemesi yapar.
 * Farklı bootloader hızları (115200 / 57600) ve DTR reset zamanlamalarını sırayla dener.
 */
export async function flashArduinoUnoWebSerial(
  port: any,
  hexString: string,
  onProgress?: FlashProgressCallback,
  onLog?: FlashLogCallback
): Promise<void> {
  const parsed = parseIntelHex(hexString);
  if (parsed.endAddress === 0) {
    throw new Error('Geçerli bir Arduino ikili kodu (HEX) bulunamadı.');
  }

  const attempts: FlashAttemptConfig[] = [
    { baudRate: 115200, resetPolarity: 'standard', postResetDelayMs: 250, label: '115200 baud (standart/250ms)' },
    { baudRate: 115200, resetPolarity: 'standard', postResetDelayMs: 50, label: '115200 baud (standart/50ms)' },
    { baudRate: 115200, resetPolarity: 'inverted', postResetDelayMs: 250, label: '115200 baud (ters DTR/250ms)' },
    { baudRate: 57600, resetPolarity: 'standard', postResetDelayMs: 250, label: '57600 baud (eski bootloader)' },
  ];

  for (let i = 0; i < attempts.length; i++) {
    const cfg = attempts[i]!;
    if (i > 0) await sleep(150);
    if (await tryFlashWithConfig(port, cfg, parsed, onProgress, onLog)) {
      return;
    }
  }

  throw new Error(
    'Arduino Uno bootloader senkronizasyonu sağlanamadı. USB kablosunu çıkarıp takarak veya başka bir USB portunda tekrar deneyin.'
  );
}
