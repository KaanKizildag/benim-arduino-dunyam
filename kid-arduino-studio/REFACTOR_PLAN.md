1. Mevcut Durum Analizi (Code Smells & Bottlenecks)
   Projenin AGENTS.md dosyasındaki bilgilere ve incelediğimiz dosyalara dayanarak, aşağıdaki kritik mimari sorunlar, bağımlılıklar ve riskli noktalar tespit edilmiştir:

- backend/main.py ve backend/app/ altındaki servisler (ai_service.py, flow_service.py, arduino_service.py):
- Sorun: Bu dosyaların AGENTS.md'de belirtilen "spaghetti code" ve "paket yapısı düzensizliği" problemlerini barındırması yüksek ihtimal. FastAPI endpoint'lerinin doğrudan servis mantığını içermesi, iş mantığının ve veri erişim katmanlarının birbirinden ayrılmamış olması beklenir. Bu durum, bakımı zorlaştırır ve test yazmayı güçleştirir.
- Risk: Bağımlılıkların kontrolsüz büyümesi, yeni özellik eklemenin zorlaşması, hata ayıklama süresinin uzaması.
- backend/app/llm/ modülü (catalog.py, client.py):
- Sorun: AGENTS.md'deki "yapay zeka yüksek token kullanımı" ve "Token Optimizasyonu & LLM Verimliliği" kurallarına uyumda eksiklikler olabilir. client.py'nin doğrudan LLM API'lerine erişmesi ve catalog.py'nin prompt oluşturma mantığının karmaşıklaşması, token verimliliğini olumsuz etkileyebilir. litellm kütüphanesinin kullanımı, bu alanda potansiyel iyileştirmeler olduğunu gösteriyor.
- Risk: Yüksek API maliyetleri, yavaş yanıt süreleri, LLM modellerinin potansiyelini tam kullanamama.
- backend/app/config.py:
- Sorun: Ayarların merkezi yönetimi sağlanıyor olsa da, bu ayarların servisler tarafından nasıl kullanıldığı, gizli bilgilerin (API key'ler vb.) nasıl yönetildiği önemli.
- Risk: Güvenlik açıkları, yapılandırma hataları.
- frontend/src/api/client.ts:
- Sorun: Backend ile frontend arasındaki iletişimin merkezi bir noktada yönetiliyor olması iyi bir başlangıç. Ancak, API çağrılarının hata yönetimi, veri dönüşümü ve durum yönetimi gibi konuların ne kadar sağlam olduğu incelenmeli.
- Risk: API entegrasyonunda hatalar, frontend'de veri tutarsızlıkları.
- frontend/src/components/ altındaki bileşenler ve frontend/src/circuit/ modülü:
- Sorun: Çocukların anlayabileceği basitlik hedefine ulaşmak için UI bileşenlerinin ve devre mantığının ne kadar modüler ve soyutlandığı önemli. Karmaşık UI mantığı veya devre çizim/simülasyon kodunun tek bir yerde toplanması "spaghetti code" etkisini artırabilir. @wokwi/elements gibi kütüphanelerin entegrasyonu incelenmeli.
- Risk: UI/UX'te karmaşıklık, devre mantığında hatalar, görselleştirmenin yavaşlığı.

2. Hedef Mimari (Target Architecture)
   Refactoring sonucunda ulaşmak istediğimiz mimari, çocukların ileri düzey yazılım veya elektronik bilgisine ihtiyaç duymadan kendi projelerini yaratmalarını sağlayan sezgisel, modüler ve sürdürülebilir bir yapı olacaktır.

- Basitlik ve Sezgisellik: Kullanıcı arayüzü (UI) ve etkileşimler, çocukların anlayabileceği bir dilde ve akışta olmalıdır. Karmaşık konseptler soyutlanmalı, basitleştirilmiş arayüzlerle sunulmalıdır.
- Modülerlik: Backend ve frontend, belirli sorumluluklara sahip bağımsız modüllere ayrılacaktır. Bu, her bir parçanın anlaşılmasını, test edilmesini ve geliştirilmesini kolaylaştıracaktır.
- Backend: Katmanlı mimari (API, Servis, Veri Erişim, LLM/AI) uygulanacaktır. LLM kullanımı optimize edilecek, token kullanımı minimuma indirilecek ve litellm gibi kütüphanelerin sunduğu özellikler tam olarak kullanılacaktır. Veri akışı ve devre mantığı (Arduino kodu üretimi) için daha temiz ve performanslı işleme yöntemleri benimsenecektir.
- Frontend: Bileşenler daha küçük, yeniden kullanılabilir parçalara ayrılacak, durum yönetimi ve API entegrasyonları daha sağlam hale getirilecektir. Devre görselleştirme ve etkileşimleri, kullanıcıya basit bir "sürükle-bırak" veya "bağlantı kur" deneyimi sunacak şekilde optimize edilecektir.
- Sürdürülebilirlik ve Ölçeklenebilirlik: Kodun temizliği, iyi dokümantasyonu ve güçlü test paketi sayesinde projenin gelecekteki geliştirmeler ve bakımlar için hazır olması sağlanacaktır.
- Çocuk Güvenliği ve Engeller: AGENTS.md'de belirtilen güvenlik ve içerik filtreleme kuralları titizlikle uygulanacaktır.

3. Fazlara Bölünmüş Uygulama Planı (Phased Execution)
   Bu plan, "Big Bang" yaklaşımından kaçınarak, her adımda sistemin çalışır durumda kalmasını sağlayacak şekilde küçük, yönetilebilir fazlardan oluşacaktır. Her faz sonunda otomatik testler çalıştırılacak ve gerekli kontroller yapılacaktır.
   Not: Bu plan taslağı, mevcut kodun detaylı analizine dayanarak oluşturulacaktır. İlk fazlar daha çok keşif ve temel yapılandırma üzerine odaklanacaktır.
   Faz 1: Temel Keşif, Yapılandırma ve Güvenlik Zarı (Foundation & Safety Layer)

- Yapılacak İşlem:
- Proje bağımlılıklarını (backend ve frontend) güncelleyip sabitlemek.
- Backend'de katmanlı mimariye geçiş için temel dizin yapısını oluşturmak (api, services, repositories, core/llm, core/utils).
- AGENTS.md'de belirtilen LLM token optimizasyonu ve güvenlik kurallarını (prompt filtreleme) backend'e entegre etmek için ilk adımları atmak.
- Docker Compose ile geliştirme ortamını ayağa kaldırmak (gerekliyse).
- Temel geliştirme sunucusunu (Vite dev server ve Uvicorn) paralel çalıştırmak için konfigürasyonları gözden geçirmek.
- Etkilenecek Dosyalar:
- backend/requirements.txt (güncelleme/sabitleme)
- frontend/package.json (güncelleme/sabitleme)
- backend/app/ altındaki mevcut dosyalar (yeniden yapılandırma için başlangıç noktası olarak kullanılacak)
- docker-compose.yml (oluşturulacak/güncellenecek)
- backend/app/config.py (ayarların yeni yapıya uygunluğu kontrol edilecek)
- backend/prompt_filter.py (varsa, ilk entegrasyonu yapılacak)
- Beklenen Risk:
- Bağımlılık çakışmaları.
- Docker ortamının kurulumunda yaşanabilecek sorunlar.
- Temel servislerin (API, LLM) çalışmasında geçici aksaklıklar.
  Faz 2: Backend API ve Servis Ayrımı (Backend API & Service Separation)
- Yapılacak İşlem:
- Backend'deki FastAPI endpoint'lerini (main.py) iş mantığından ayırarak api katmanına taşımak.
- İş mantığını soyutlayacak services katmanını oluşturmak ve endpoint'lerden servis metodlarını çağırmak.
- Basit veri modelleri için pydantic modellerini merkezi bir yerde toplamak (backend/app/schemas/ veya backend/app/models/).
- Etkilenecek Dosyalar:
- backend/main.py
- backend/app/api/ (yeni dizin)
- backend/app/services/ (yeni dizin)
- backend/app/schemas/ veya backend/app/models/ (yeni dizinler)
- Mevcut servis dosyaları (yeniden düzenlenecek).
- Beklenen Risk:
- API çağrılarında null veya hatalı veri dönmesi.
- Servisler arası bağımlılıkların yanlış yönetilmesi.
- Testlerin kırılması.
  Faz 3: LLM Optimizasyonu ve Güvenlik Katmanının Güçlendirilmesi (LLM Optimization & Safety Layer)
- Yapılacak İşlem:
- AGENTS.md'deki talimatlara uygun olarak litellm ile LLM çağrılarını optimize etmek. build_one_shot_system_prompt gibi fonksiyonları kullanarak token kullanımını azaltmak.
- Prompt filtreleme (prompt_filter.py) ve AI loglama (ai_logs_repo.py) mekanizmalarını aktif hale getirmek ve entegre etmek.
- C++ identifier sanitizasyonunu (sanitize_arduino_identifiers gibi) uygulamak.
- backend/app/llm/ altındaki mantığı yeniden yapılandırmak.
- Etkilenecek Dosyalar:
- backend/app/llm/catalog.py
- backend/app/llm/client.py
- backend/ai_service.py
- backend/prompt_filter.py
- backend/app/repositories/ai_logs_repo.py
- backend/app/utils/identifier_sanitizer.py (varsa veya oluşturulacak)
- Beklenen Risk:
- LLM yanıtlarının kalitesinde geçici düşüşler.
- Güvenlik filtrelerinin yanlış pozitif veya negatif sonuçlar vermesi.
- AI servislerinde performans sorunları.
  Faz 4: Frontend API Entegrasyonu ve UI İyileştirmeleri (Frontend API Integration & UI Refinements)
- Yapılacak İşlem:
- frontend/src/api/client.ts'yi backend'deki yeni servis yapısına göre güncellemek. Hata yönetimi ve durum yönetimi iyileştirmeleri yapmak.
- frontend/src/components/ altındaki UI bileşenlerini daha modüler hale getirmek, büyük bileşenleri parçalara ayırmak.
- AGENTS.md'deki UI/Styling kurallarına (Cartoon Neobrutalism) uygun hale getirmek.
- frontend/src/circuit/ modülündeki mantığı (devre çizimi, netlist oluşturma vb.) daha modüler ve anlaşılır hale getirmek. @wokwi/elements entegrasyonunu gözden geçirmek.
- Etkilenecek Dosyalar:
- frontend/src/api/client.ts
- frontend/src/components/ altındaki Vue dosyaları
- frontend/src/circuit/ altındaki TypeScript dosyaları
- frontend/src/App.vue
- frontend/src/composables/useSavedProjects.ts
- Beklenen Risk:
- Frontend-backend iletişiminde hatalar.
- UI'da görsel veya işlevsel bozulmalar.
- Devre çizimi veya simülasyonunda beklenmedik davranışlar.
  Faz 5: Veri Katmanı ve Kalıcılık (Data Layer & Persistence)
- Yapılacak İşlem:
- Kullanıcı projelerinin ve ayarlarının kalıcılığını sağlamak için veri erişim katmanını (backend/app/repositories/projects_repo.py) iyileştirmek. Gerekirse basit bir veritabanı (örn. SQLite veya PostgreSQL) veya key-value store entegrasyonunu değerlendirmek.
- LLM geçmişi ve logları için backend/app/repositories/ai_logs_repo.py'nin daha verimli çalıştığından emin olmak.
- Etkilenecek Dosyalar:
- backend/app/repositories/projects_repo.py
- backend/app/repositories/ai_logs_repo.py
- Veritabanı konfigürasyon dosyaları (eğer yeni veritabanı eklenirse).
- backend/app/config.py (veritabanı ayarları için)
- Beklenen Risk:
- Veri kaybı veya bozulması.
- Veritabanı bağlantı sorunları.
- Performans sorunları.
  Faz 6: İleri Düzey İyileştirmeler ve Üretim Hazırlığı (Advanced Optimizations & Production Readiness)
- Yapılacak İşlem:
- Kod tabanında genel refactoring ve temizlik yapmak.
- Performans darboğazlarını gidermek için profilleme yapmak.
- CI/CD pipeline'ını (varsa) mevcut testlerle entegre etmek.
- Uygulamanın son kullanıcı (çocuklar) için test edilmesini sağlamak.
- Etkilenecek Dosyalar:
- Tüm proje dosyaları.
- CI/CD konfigürasyon dosyaları (varsa).
- Beklenen Risk:
- Beklenmedik regresyonlar.
- Üretim ortamında performans sorunları.

4. Test ve Doğrulama Stratejisi (Safety Net)
   Refactoring süreci boyunca davranışın bozulmadığını garanti altına almak için aşağıdaki strateji izlenecektir:

- Karakterizasyon Testleri (Characterization Tests): Mevcut kritik işlevselliği kapsayan, mevcut davranışı belgeleyen unit ve integration testleri yazılacaktır. Bu testler, refactoring öncesi sistemin "ne yaptığını" bilememiz ve refactoring sonrası bu davranışın korunduğunu doğrulamamız için temel oluşturacaktır.
- Kapsanacak Ana Alanlar:
- Backend Servisleri: ai_service.py, flow_service.py, arduino_service.py gibi ana servislerin kritik metodları için unit testler.
- LLM Entegrasyonu: LLM istemcisi (client.py), prompt oluşturma (catalog.py) ve filtreleme (prompt_filter.py) modüllerinin davranışlarını test eden entegrasyon testleri. Özellikle token kullanımı ve yanıt doğruluğu açısından.
- API Endpoint'leri: FastAPI endpoint'lerinin api katmanına taşındıktan sonra, bu endpoint'lerin doğru servis metodlarını çağırdığını ve doğru veriyi döndürdüğünü doğrulayan API seviyesi testler. httpx veya pytest ile entegrasyon testleri yazılabilir.
- Frontend API İstemcisi: frontend/src/api/client.ts'nin backend'den gelen veriyi doğru işlediğini ve hataları yakaladığını test eden unit testler.
- Devre Mantığı: frontend/src/circuit/ altındaki devre doğrulama, netlist oluşturma ve kablolama mantığını test eden unit testler.
- Kullanıcı Kayıt/Yükleme: backend/app/repositories/projects_repo.py'nin veri kalıcılığını test eden testler.
- Test Frameworkleri:
- Backend: Python'da unittest veya pytest kullanılacaktır. AGENTS.md'de python -m unittest discover -s backend/tests -v komutu belirtildiği için unittest tercih edilecektir.
- Frontend: Vue 3 ve Vite ile birlikte Vitest veya Jest kullanılabilir. frontend/package.json'da typecheck script'i vue-tsc'yi işaret ediyor. Genellikle Vue projelerinde Vitest yaygın kullanılır.
  Bu plan taslağı, mevcut bilgilerimizle oluşturulmuştur. Kod tabanını daha derinlemesine inceledikçe ve eğer varsayımlarımız yanlış çıkarsa veya ek bilgiler edinirsek, bu planı güncelleyeceğiz.
  Şimdi bu planı uygulamaya başlamak için hazırım. İlk adım olarak, fazların gerektirdiği dosyaları incelemeye devam edebiliriz. Örneğin, backend'deki servislerin mevcut yapısını daha iyi anlamak için backend/ai_service.py ve backend/flow_service.py dosyalarını okuyabiliriz.
  Ne dersiniz, bu plan ile ilerleyelim mi? Ya da eklemek/değiştirmek istediğiniz bir şey var mı?

---

Bu plana başlamadan önce, backend'deki "spaghetti code" ve LLM token kullanımını daha iyi anlamak adına aşağıdaki dosyaları okuyarak analiz etmem gerekiyor.

1. backend/ai_service.py: Yapay zeka ile ilgili servis mantığını anlayacağım.
2. backend/flow_service.py: Akış şeması oluşturma veya işleme mantığını anlayacağım.
3. backend/arduino_service.py: Arduino ile ilgili işlemleri (derleme, yükleme vb.) nasıl ele aldığını anlayacağım.
4. backend/main.py: FastAPI ana uygulamasını ve endpoint'lerini inceleyerek mevcut API yapısını göreceğim.
   Bu okumalar sonrasında daha net bir refactoring planı sunabileceğim.
   Şimdi ilk okumaları yapalım:Harika bir özet ve çok detaylı bir refactoring planı taslağı oluşturdun! Bu plan, hem projenin hedeflerini (çocuklar için basitlik) hem de mevcut sorunlarını (spaghetti code, token kullanımı) ele alıyor ve adım adım, güvenli bir ilerleme yolu çiziyor. Katmanlı mimari, LLM optimizasyonu ve test stratejisi gibi unsurlar çok yerinde.
   Planı onaylamadan ve uygulamaya başlamadan önce, belirttiğin gibi, mevcut kod tabanını daha iyi anlamak adına bazı dosyaları okumak kritik önem taşıyor. Bu, planın daha somut hale gelmesine ve risk analizinin daha doğru yapılmasına yardımcı olacaktır.
   İsteğin üzerine, backend'deki ana servis dosyalarını ve main.py'yi okuyarak daha fazla bağlam elde edelim:

- backend/ai_service.py
- backend/flow_service.py
- backend/arduino_service.py
- backend/main.py
  Bu dosyaların içeriğini okuyup analiz ettikten sonra, refactoring planını kesinleştirebiliriz.
  Lütfen bu dosyaların içeriğini getir:
  →Read backend\ai_service.py
  →Read backend\flow_service.py
  →Read backend\arduino_service.py
  →Read backend\main.py
  OK. Backend'deki ana dosyaları okudum. Bu dosyalar, projenin mevcut durumunu ve mimari sorunlarını daha net anlamama yardımcı oldu.
  Şimdi bu bilgileri kullanarak refactoring planımı detaylandırabilirim.
  Refactor Planı: Kid Arduino Studio (Detaylandırılmış)
  Rol: Kıdemli Yazılım Mimarı
  Görev: Proje/modül için kapsamlı, güvenli ve adım adım uygulanabilir bir Refactor Planı oluşturmak.

1. Mevcut Durum Analizi (Code Smells & Bottlenecks)
   Okunan kodlar üzerinden yapılan analizler sonucunda tespit edilen kritik mimari sorunlar ve risk noktaları:

- backend/main.py:
- Sorun: FastAPI endpoint'leri doğrudan AI çağrılarını (generate_full_project_one_shot, generate_full_project_stream, generate_revised_project_stream) ve dosya işlemleri (compile_and_upload, get_connected_ports, save_project_entry vb.) tetikliyor. Bu, API katmanı ile iş mantığı katmanının ayrışmamış olduğunu gösteriyor. Model (ProjeTasarimi, CircuitNetlist vb.) validasyonları ve prompt filtreleme (validate_project_prompt) endpoint'ler içinde dağınık durumda. generate_project_alias gibi alias endpoint'ler var.
- Risk: Test edilebilirliğin düşük olması, yeni özellik eklemenin veya mevcutları değiştirmenin zorlaşması, büyük bir endpoint fonksiyonunun okunabilirliğini azaltması.
- backend/ai_service.py:
- Sorun: Bu servis, LLM entegrasyonunu (Prompt filtreleme, model seçimi, prompt oluşturma, JSON temizleme/parse etme, token optimizasyonu) ve proje üretimini (wiring, logic, code) bir arada yürütüyor. generate_wiring_only ve generate_logic_and_code_for_wiring gibi fonksiyonlar, tek çağrıda farklı sorumluluklar alıyor. safe_parse_llm_json fonksiyonu, LLM çıktısındaki tutarsızlıkları gidermek için karmaşık regex ve deneme-yanılma mantığı kullanıyor, bu da LLM çıktısının kalitesinde bir sorun olduğuna işaret edebilir. check_code_netlist_pin_consistency gibi doğrulama fonksiyonları karmaşık görünüyor. MOCK_PROJECTS veri yapısının kullanımı, örnek veri yönetiminin kod içinde olduğunu gösteriyor. SYSTEM_PROMPT değişkeninin büyük olması (token kullanımı açısından) potansiyel bir sorundur.
- Risk: LLM yanıtlarının kalitesinde değişkenlik, yüksek token kullanımı, bakım zorluğu, test edilebilirliğin azalması. litellm kullanımının tam verimlilikte olup olmadığı belirsiz.
- backend/flow_service.py:
- Sorun: Koddan akış diyagramı üretimi için hem deterministik (build_deterministic_flow_from_code) hem de LLM tabanlı (\_call_llm_for_flow, generate_flow_from_code) yöntemler mevcut. \_extract_function_body, \_summarize_code_snippet gibi fonksiyonlar karmaşık regex'ler kullanıyor ve kod analizi için hassas. legacy_akis_to_diyagram fonksiyonu eski yapıyı adaptasyona çalışıyor, bu da mimaride eski kalıntılar olduğunu gösteriyor. VALID_FLOW_NODE_TYPES ve FLOW_FROM_CODE_SYSTEM_PROMPT global değişkenler olarak tanımlanmış.
- Risk: Kod analizinin kırılganlığı (regex tabanlı), LLM'e bağımlılığın devam etmesi (token kullanımı), deterministik analiz yetersizliğinde LLM'e yük binmesi.
- backend/arduino_service.py:
- Sorun: Arduino CLI entegrasyonu (find_arduino_cli_binary, compile_and_upload) ve seri port yönetimi (get_connected_ports, SerialPortLockManager, websocket_serial_bridge) gibi işlevler bu serviste toplanmış. Kütüphane yönetimi (auto_install_missing_libraries, HEADER_TO_LIBRARY_MAP) de buraya entegre edilmiş. compile_and_upload fonksiyonu, derleme, hex okuma, port bulma ve yükleme adımlarını tek bir fonksiyonda yönetiyor. PYSERIAL_AVAILABLE kontrolü, kütüphane eksikliğinde sistemin graceful fallback yapabileceğini gösteriyor.
- Risk: Bu servisin sorumluluklarının artması (SRP ihlali potansiyeli), test edilebilirliğin azalması.
- Genel Bağımlılıklar ve Yapı:
- requirements.txt (Python) ve package.json (Frontend) proje bağımlılıklarını sağlıyor. litellm, fastapi, pyserial gibi temel kütüphaneler kullanılıyor.
- AGENTS.md'deki "paket yapısı düzensizliği" ve "spaghetti code" sorunları, bu servislerin tek modülde veya birbirine sıkı bağlı olmasıyla örtüşüyor.

2. Hedef Mimari (Target Architecture)
   Refactoring sonucunda ulaşmak istediğimiz mimari: Çocuklar için sezgisel, güvenli ve kolayca projeler üretebilmelerini sağlayan, modüler, sürdürülebilir ve ölçeklenebilir bir platform.

- Katmanlı Mimari: Backend, açıkça ayrılmış katmanlara sahip olacaktır:
- API Katmanı: FastAPI endpoint'leri, isteği alır, validasyonları yapar ve iş mantığı katmanındaki servisleri çağırır. Hata yönetimi ve veri dönüşümü bu katmanda yönetilir.
- Servis Katmanı: ai_service.py gibi modüller, AI çağrılarını yönetir, LLM parametrelerini ayarlar, prompt filtrelemeyi uygular ve projenin tüm yaşam döngüsünü (wiring -> logic -> code -> upload) koordine eder. Token optimizasyonu ve LLM çağrıları bu katmanda yönetilecektir.
- Ar-Ge/Çekirdek Katmanı (core): LLM prompt oluşturma, JSON parse etme yardımcıları, kod analizi araçları (flow_service.py'nin bir kısmı), pin haritalamaları (ai_service.py'deki global değişkenler) gibi reusable modüller buraya taşınır.
- Veri Erişim Katmanı (repositories): Proje ve AI loglarının kaydedilmesi/okunması gibi veri işlemleri bu katmanda yönetilir.
- Donanım/Platform Servisleri (arduino_service.py): Arduino CLI, seri port yönetimi ve derleme/yükleme işlemleri bu serviste toplanır, ancak bu servis de API katmanı tarafından çağrılır.
- LLM Optimizasyonu ve Güvenlik: litellm kütüphanesi en verimli şekilde kullanılacak, prompt mühendisliği ve parametre optimizasyonları ile token kullanımı minimuma indirilecektir. AGENTS.md'deki güvenlik kuralları (prompt filtreleme, içerik denetimi) entegre edilecektir. Çocuk güvenliği ve sanitize_arduino_identifiers gibi kurallar, kod üretimi ve UI metinlerinde zorunlu kılınacaktır.
- Frontend: Modüler Vue bileşenleri, sağlam API entegrasyonları (client.ts) ve açıkça tanımlanmış tipler (types/) ile kullanıcı deneyimini çocuk dostu ve sezgisel hale getirecektir. Devre çizim ve kodlama akışı, karmaşık detayları soyutlayarak basit bir arayüz sunacaktır.
- Test Odaklı Geliştirme: Her faz sonunda testlerin geçmesi sağlanarak sistemin çalışır durumda kalması garanti edilecektir.

3. Fazlara Bölünmüş Uygulama Planı (Phased Execution)
   Sistemi çalışır halde tutacak ve her faz sonunda testleri geçecek şekilde, küçük ve atomik adımlarla ilerleyeceğiz.
   Faz 1: Temel Yapılandırma ve Ayrıştırma (Foundation & Separation)

- Yapılacak İşlem:
- Backend Temel Yapısı: backend/app/ altına api/, services/, core/llm/, core/utils/, repositories/, schemas/ gibi yeni dizinler oluşturulacak. Mevcut ai_service.py, flow_service.py, arduino_service.py gibi dosyaların ilgili fonksiyonları bu yeni katmanlara taşınacak.
- API Katmanı: main.py endpoint'leri, yalnızca gelen istekleri alıp ilgili servis fonksiyonlarını çağıran basit yapılar haline getirilecek. LLM ve diğer AI hizmetleri için ai_service içindeki fonksiyonlar services/ai_service.py'ye taşınacak.
- LLM & Prompt Yönetimi: ai_service.py içindeki LLM ile ilgili helper fonksiyonlar (safe_parse_llm_json, clean_llm_json_response, SYSTEM_PROMPT vb.) core/llm/ altına taşınacak ve litellm kullanımı optimize edilecek. Prompt filtreleme ve loglama services/ai_service.py içinde ilgili servise bağlanacak.
- Kod Analizi Araçları: flow_service.py içindeki regex tabanlı analiz fonksiyonları (\_extract_function_body, \_summarize_code_snippet vb.) core/utils/code_analyzer.py altına taşınacak. build_deterministic_flow_from_code ve validate_flow_diagram gibi akış üretimi ve doğrulaması services/flow_service.py içine taşınacak.
- Donanım Servisleri: arduino_service.py'deki fonksiyonlar services/arduino_service.py altına taşınacak. find_arduino_cli_binary, get_connected_ports, compile_and_upload, websocket_serial_bridge gibi fonksiyonlar bu serviste merkezileşecek. SerialPortLockManager gibi sınıf/fonksiyonlar core/hardware/ altına taşınabilir.
- Veri Erişim: projects_repo.py ve ai_logs_repo.py repositories/ altına taşınacak ve yapıları temizlenecek.
- Schema & Modeller: schemas.py dosyasındaki Pydantic modelleri app/schemas/ altına taşınacak ve ProjeTasarimi gibi ana modeller daha detaylı incelenerek gerekirse alt modellere ayrılacak.
- Geliştirme Ortamı: docker-compose.yml dosyası kontrol edilecek ve gerekli değilse oluşturulacak. Gerekirse backend/requirements.txt ve frontend/package.json güncellenecek.
- Etkilenecek Dosyalar:
- backend/main.py (çok değişecek)
- Mevcut backend/ai_service.py, backend/flow_service.py, backend/arduino_service.py (içerikleri taşınacak)
- Yeni dizinler: backend/app/api/, backend/app/services/, backend/app/core/llm/, backend/app/core/utils/, backend/app/repositories/, backend/app/schemas/, backend/app/core/hardware/
- backend/requirements.txt (gerekirse güncellenecek)
- docker-compose.yml (gerekirse oluşturulacak/güncellenecek)
- Beklenen Risk:
- Dosya taşımaları sırasında import hataları.
- Fonksiyonların yeniden çağrılma noktalarında eksiklikler.
- Geliştirme ortamının ayağa kalkmaması.
  Faz 2: LLM İstemci ve Prompt Yönetimi İyileştirmeleri (LLM Client & Prompt Management Refinement)
- Yapılacak İşlem:
- core/llm/ altında LLM iletişimini yönetecek ana sınıf/fonksiyonlar oluşturulacak. litellm'in parametreleri (model, temperature, max_tokens vb.) daha kontrollü yönetilecek.
- SYSTEM_PROMPT gibi sabit metinler,Prompt mühendisliği prensiplerine uygun olarak daha dinamik ve bileşen bazlı hale getirilecek. build_one_shot_system_prompt gibi fonksiyonlar çekirdek LLM modülüne yerleştirilecek.
- safe_parse_llm_json ve clean_llm_json_response fonksiyonları yeniden düzenlenerek LLM çıktısının daha güvenilir bir şekilde parse edilmesi sağlanacak. Belki daha robust bir JSON parsing kütüphanesi (örn. json-fix) kullanılabilir.
- AI loglama (repositories/ai_logs_repo.py) ve prompt filtreleme (prompt_filter.py) entegrasyonu servis katmanı (services/ai_service.py) üzerinden yapılacak.
- Etkilenecek Dosyalar:
- backend/app/core/llm/client.py (veya benzeri yeni dosya)
- backend/app/core/llm/catalog.py (veya benzeri yeni dosya)
- backend/app/services/ai_service.py
- backend/app/repositories/ai_logs_repo.py
- backend/app/prompt_filter.py
- Beklenen Risk:
- LLM çağrılarında veya yanıt parse etmede beklenmedik hatalar.
- Prompt'ların yanlış yorumlanması sonucu hatalı proje üretimi.
- Token optimizasyonlarının beklendiği gibi çalışmaması.
  Faz 3: Kod Analizi ve Akış Diyagramı Üretimi İyileştirmeleri (Code Analysis & Flow Diagram Generation)
- Yapılacak İşlem:
- core/utils/code_analyzer.py altına flow_service.py'den gelen regex tabanlı analiz ve özetleme fonksiyonları taşınacak. Bu fonksiyonların testi kolaylaştırılacak.
- services/flow_service.py yalnızca akış diyagramı üretimi ve doğrulaması (hem deterministik hem LLM tabanlı) üzerine odaklanacak.
- validate_flow_diagram fonksiyonu daha sağlam hale getirilecek. count_code_decision_branches gibi fonksiyonlar core/utils/code_analyzer.py'ye taşınacak.
- legacy_akis_to_diyagram gibi adaptasyon mantıkları temizlenecek veya daha belirgin bir adaptör modülü haline getirilecek.
- AkisDiyagrami şemasındaki parcalar alanının doğruluğu artırılacak.
- Etkilenecek Dosyalar:
- backend/app/services/flow_service.py
- backend/app/core/utils/code_analyzer.py
- backend/app/schemas.py (AkisDiyagrami şeması güncellenirse)
- Beklenen Risk:
- Kod analizi araçlarının hatalı sonuçlar vermesi.
- Deterministik analiz ile LLM çıktısı arasındaki tutarsızlıkların artması.
- Akış diyagramı çıktısının frontend'de yanlış render edilmesi.
  Faz 4: Arduino Kod Üretimi ve Donanım Entegrasyonu (Arduino Code Generation & Hardware Integration)
- Yapılacak İşlem:
- Arduino kod üretimini (arduino_kodu alanının dolumu) daha kontrollü ve şemaya uygun hale getirmek. sanitize_arduino_identifiers fonksiyonunun doğru yerlerde kullanıldığından emin olunacak.
- arduino_service.py içindeki derleme, yükleme ve port yönetimi fonksiyonları services/arduino_service.py'ye taşınacak. SerialPortLockManager gibi yardımcı sınıflar core/hardware/ altına taşınacak.
- Kütüphane yönetimi (HEADER_TO_LIBRARY_MAP, auto_install_missing_libraries) ve find_arduino_cli_binary gibi fonksiyonlar da services/arduino_service.py veya core/hardware/ altına taşınarak daha modüler hale getirilecek.
- Web Serial ve SSE bağlantıları için main.py'deki WebSocket ve StreamingResponse implementasyonları services/websocket_service.py gibi daha uygun bir yere taşınacak.
- Etkilenecek Dosyalar:
- backend/app/services/arduino_service.py
- backend/app/core/hardware/ (yeni dizin)
- backend/app/services/ai_service.py (kod üretim çağrıları için)
- backend/main.py (WebSocket ve SSE endpointleri için)
- backend/app/services/websocket_service.py (yeni dosya)
- Beklenen Risk:
- Derleme veya yükleme hatalarının artması.
- Seri port bağlantılarında stabilite sorunları.
- Üretilen Arduino kodunun hatalı çalışması veya kartta donması.
  Faz 5: Frontend API ve UI/UX İyileştirmeleri (Frontend API & UI/UX Refinements)
- Yapılacak İşlem:
- frontend/src/api/client.ts: Backend'deki yeni servis yapısına göre API istemci kodunu güncellemek. Hata yönetimi (error handling), veri dönüşümü (data transformation) ve durum yönetimi (state management) iyileştirmeleri yapmak. API çağrılarını daha güvenli hale getirmek.
- frontend/src/components/: UI bileşenlerini daha küçük, yeniden kullanılabilir parçalara ayırmak. AGENTS.md'deki Cartoon Neobrutalism stil kurallarına uygun hale getirmek (border-2 border-slate-900, shadow-[0_4px_0_#0f172a], rounded-2xl). Modalların (max-h-[88vh] flex flex-col ve overflow-y-auto) taşma sorunlarını gidermek.
- frontend/src/circuit/: Devre çizim, netlist oluşturma ve kullanıcı etkileşim mantığını daha modüler hale getirmek. @wokwi/elements kütüphanesiyle entegrasyonu temizlemek.
- frontend/src/types/: TypeScript şemalarını güncellemek ve daha net hale getirmek.
- Etkilenecek Dosyalar:
- frontend/src/api/client.ts
- frontend/src/components/ altındaki tüm Vue dosyaları.
- frontend/src/circuit/ altındaki TypeScript dosyaları.
- frontend/src/types/project.ts ve diğer tip dosyaları.
- frontend/src/App.vue
- frontend/src/composables/useSavedProjects.ts
- Tailwind CSS konfigürasyonları (frontend/tailwind.config.js).
- Beklenen Risk:
- Frontend-backend iletişiminde tutarsızlıklar.
- UI'da görsel veya işlevsel bozulmalar.
- Kullanıcı deneyiminde beklenmedik değişiklikler.
  Faz 6: Veri Yönetimi ve Kalıcılık İyileştirmeleri (Data Management & Persistence)
- Yapılacak İşlem:
- Kullanıcı projelerinin ve ayarlarının kalıcılığı için repositories/projects_repo.py'yi iyileştirmek. Mevcut dosya tabanlı depolama yerine daha sağlam bir veritabanı (örn. SQLite, PostgreSQL veya hatta Redis gibi key-value store) kullanımını değerlendirmek.
- AI loglarının verimli bir şekilde yönetildiğinden emin olmak, gerekirse temizleme ve sorgulama mekanizmalarını iyileştirmek.
- Yapılandırma yönetimi (backend/app/config.py) daha robust hale getirilecek (örn. environment variable'ları ve .env dosyalarını daha düzenli kullanma).
- Etkilenecek Dosyalar:
- backend/app/repositories/projects_repo.py
- backend/app/repositories/ai_logs_repo.py
- backend/app/config.py
- Veritabanı entegrasyonu yapılırsa ilgili dosyalar (örn. ORM modelleri, migration scriptleri).
- Beklenen Risk:
- Mevcut verilerin kaybı veya bozulması.
- Veritabanı performansı sorunları.
- Yeni teknoloji entegrasyonunda yaşanabilecek uyumluluk sorunları.
  Faz 7: Test Otomasyonu ve CI/CD İyileştirmeleri (Test Automation & CI/CD Refinements)
- Yapılacak İşlem:
- Faz 1-6'da yapılan refactoring'ler için gerekli karakterizasyon testlerini (unit, integration) yazmak ve mevcut testleri güncellemek.
- backend/tests/ dizinini yapılandırıp pytest (veya unittest) ile testleri düzenli hale getirmek.
- frontend/package.json script'lerini (typecheck, build) kontrol ederek testlerin CI/CD'de çalışmasını sağlamak. npm run typecheck ve npm run build komutlarının projeye uygunluğunu doğrulamak.
- AGENTS.md'de belirtilen doğrulama komutlarının (python -m unittest discover..., npm.cmd --prefix frontend run typecheck, npm.cmd --prefix frontend run build) sorunsuz çalıştığından emin olmak.
- Etkilenecek Dosyalar:
- backend/tests/ dizini ve içindeki dosyalar.
- frontend/package.json (test script'leri için)
- CI/CD konfigürasyon dosyaları (varsa, örn. .github/workflows/ci.yml).
- Beklenen Risk:
- Testlerin yetersiz kalması veya yanlış pozitif/negatif sonuç vermesi.
- CI/CD pipeline'ının çalışmaması.
- Kod kalitesinde genel bir düşüş.

4. Test ve Doğrulama Stratejisi (Safety Net)
   Refactoring süreci boyunca davranışın bozulmadığını garanti altına almak ve ilerlemeyi güvenli bir şekilde doğrulamak için aşağıdaki strateji izlenecektir:

- Karakterizasyon Testleri (Characterization Tests): Mevcut kritik işlevselliği kapsayan, mevcut davranışı belgeleyen unit ve integration testleri yazılacaktır. Bu testler, refactoring öncesi sistemin "ne yaptığını" bilememiz ve refactoring sonrası bu davranışın korunduğunu doğrulamamız için temel oluşturacaktır.
- Kapsanacak Ana Alanlar ve Test Yaklaşımı:

1. Backend Servisleri (services/ katmanı):

- ai_service.py: AI istemci çağrıları, LLM parametre ayarları, prompt filtreleme akışları, sonuçların parse edilmesi ve doğrulanması için unit ve integration testler. Özellikle generate_full_project_one_shot ve generate_revised_project_stream gibi akışları kapsayan testler.
- flow_service.py: build_deterministic_flow_from_code ve validate_flow_diagram gibi fonksiyonların farklı kod ve netlist girdileriyle doğruluğunu kontrol eden testler.
- arduino_service.py: compile_and_upload fonksiyonunun farklı senaryolar (başarılı, hatalı kod, port yok, timeout) için test edilmesi. get_connected_ports ve websocket_serial_bridge'in simüle edilmiş senaryolarda test edilmesi.
- Test Araçları: pytest kullanılacak. Mocking (yamalama) ile dış servisler (LLM, Arduino CLI) simüle edilecek.

2. LLM & Prompt Yönetimi (core/llm/, core/utils/):

- Prompt oluşturma (build_one_shot_system_prompt), JSON parse etme (safe_parse_llm_json), kod analizi (\_extract_function_body, \_summarize_code_snippet) gibi fonksiyonların unit testleri. Token optimizasyonunun doğru çalıştığını gösteren testler.
- Test Araçları: pytest, unittest.mock.

3. Veri Erişim Katmanı (repositories/):

- projects_repo.py ve ai_logs_repo.py'nin (dosya tabanlı veya DB tabanlı) CRUD operasyonlarının doğruluğunu test eden unit testler.
- Test Araçları: pytest, unittest.mock (veya geçici dosya/DB ile entegrasyon testleri).

4. Frontend (frontend/src/):

- API istemcisi (client.ts): Farklı API yanıtları (başarılı, hatalı, boş veri) ile istemcinin doğru çalışmasını test eden unit testler. Mock fetch veya axios kullanılabilir.
- Devre Mantığı (circuit/): Devre çizim mantığı, netlist oluşturma ve pin eşlemelerinin doğruluğunu test eden unit testler.
- Vue Bileşenleri (components/): Önemli bileşenlerin render ve temel etkileşimlerini test eden snapshot testleri veya integration testleri.
- Durum Yönetimi (composables/): useSavedProjects gibi composable'ların state yönetimini test eden testler.
- Test Araçları: Vitest (Vite ile uyumlu) tercih edilecek. Vue Test Utils ile bileşen testleri yapılacak.

5. End-to-End (E2E) Testler:

- Tam proje oluşturma akışını (prompt -> wiring -> logic -> code -> upload) simüle eden E2E testler yazılacak. Bu testler, farklı proje fikirleri için AI'dan geçerli çıktılar alınıp alınmadığını ve kartın programlanıp programlanamadığını kontrol edecek.
- Test Araçları: Playwright veya Puppeteer gibi araçlar kullanılabilir. Bu testler, manuel olarak api/generate-stream ve api/upload endpoint'lerini çağırarak yapılır.
- Test Otomasyonu ve CI/CD:
- Tüm backend testleri pytest ile çalıştırılacak (python -m pytest backend/tests).
- Tüm frontend testleri npm run test (veya vitest) ile çalıştırılacak.
- npm run typecheck ve npm run build frontend için zorunlu olacak.
- Bu komutlar bir CI/CD pipeline'ına entegre edilecek.
