import { createApp } from 'vue';
import './style.css';
import App from './App.vue';
import { router } from './router';

// Standart Wokwi Web Components (@wokwi/elements) paketini kaydet
import '@wokwi/elements';
// Wokwi resmi paketinde bulunmayan Breadboard elemanını gerçek pin matrisiyle kaydet
import './components/wokwi-breadboard';
// 2 bacaklı ayrık LDR (Foto-direnç) elemanını kaydet
import './components/wokwi-photoresistor';
// Genişletilmiş Bluetooth (HC-05/06), Motor Sürücü (L293D/L298N), DC Motor ve sensör modüllerini kaydet
import './components/wokwi-custom-modules';

createApp(App).use(router).mount('#app');
