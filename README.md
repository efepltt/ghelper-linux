# G-Helper Linux (ASUS TUF / ROG)

Windows'taki [seerge/g-helper](https://github.com/seerge/g-helper) uygulamasından esinlenerek **ASUS TUF / ROG** dizüstü bilgisayarlar (`asus-armoury` ve `asus-nb-wmi` sürücüleri) için geliştirilmiş hafif, yerel **Python + GTK3** kontrol merkezi.

## Özellikler (v2.0)

* **Canlı Donanım Takibi (Arka Plan Telemetri):** CPU/GPU sıcaklığı, anlık Watt (W) tüketimi, CPU/GPU fan RPM değerleri ve batarya durumu.
* **Performans Modları & Profil Bazlı CPU Boost:** `Sessiz (Silent)` / `Dengeli (Balanced)` / `Turbo` (`platform_profile` + `Fn+F5` donanım senkronizasyonu) ve her profil için ayrı kaydedilen anlık **CPU Boost** kontrolü.
* **İnteraktif Özel Fan Eğrileri:** CPU ve GPU için 8 noktalı sürükle-bırak Cairo fan eğrisi editörü (`asus_custom_fan_curve`) ve canlı sıcaklık göstergesi.
* **CPU & GPU Güç Limitleri:** Modern `asus-armoury` (ve `asus-nb-wmi` fallback) ile AMD Ryzen TDP (`SPL`, `sPPT`, `fPPT`) ve NVIDIA Dynamic Boost / Sıcaklık Hedefi (pilde firmware kilitli kanallar için AC ayarını korur).
* **GPU / MUX Modları & NVIDIA Uygulama Yöneticisi:** `Eco (iGPU)`, `Standard (Hibrit)`, `Ultimate (Sadece RTX)` + MUX güvenlik kilidi; harici GPU'yu uyanık tutan uygulamaları listeleme ve kapatma.
* **Ekran Kontrolleri & Akıllı Priz/Pil Otomasyonu:** Anlık `60 Hz` / `144 Hz` geçişi, **manuel öncelikli** otomatik 60/144 Hz & Panel Overdrive geçişi, **Gece Işığı (Kelvin)**, titreşimsiz yazılımsal karartma ve **Uyanık Tut (Caffeine)**.
* **Klavye RGB (Canlı Önizleme):** Parlaklık (0–3), efekt (`Statik`, `Nefes`, `Renk Döngüsü`, `Strobe`), hız, anlık canlı önizlemeli renk seçici, hızlı renkler ve açılış/uyku ışık kontrolü.
* **Batarya Şarj Sınırı & Sağlık Göstergesi:** %40–%100 arası kalıcı şarj sınırı (açılışta ve uykudan uyanınca `systemd` ile otomatik uygulanır) + batarya sağlığı / kapasite / yıpranma bilgi balonu.
* **Sistem Çekmecesi (Tray) & Armoury Crate Kısayol Tuşu:** Linux Mint Cinnamon yerli `XApp.StatusIcon` desteği (`AyatanaAppIndicator3` fallback) ve klavyedeki Armoury Crate (`XF86Launch1` / `XF86Launch3`) tuşuyla anında aç/gizle.

## Kurulum & Çalıştırma

```bash
git clone https://github.com/efepltt/ghelper-linux.git
cd ghelper-linux
chmod +x install.sh
./install.sh
ghelper-linux
```

## Kaldırma

```bash
./uninstall.sh
```

## Güvenlik Mimarisi

Uygulama arayüzü standart kullanıcı yetkisiyle çalışır. Donanım `sysfs` yazma işlemleri yalnızca `root:root` sahipli `/usr/local/libexec/ghelper-helper` üzerinden, sıkı aralık kontrolü ve izinli yol (allowlist) doğrulamasıyla yapılır.

## Lisans

[MIT](LICENSE)
