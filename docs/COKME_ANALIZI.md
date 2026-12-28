# python.exe / Qt Native Çökme İncelemesi

Tarih: 26.12.2026. Platform: Windows NT 10.0, build 26300, x64.

## Sonuç

Bu makinede **PyQt5 5.15.12 + Qt 5.15.2** kombinasyonu, uygulamadan bağımsız
Qt başlangıcında hata üretti. Aynı Python 3.12.14, aynı Qt DLL'i ve aynı SIP
12.20.2 ile yalnızca PyQt5 **5.15.11** kullanıldığında temiz başlangıç/kapanış
elde edildi. Bu nedenle ana ortam temiz kuruldu ve doğrulanan sürüm sabitlendi.

Bu sonuç belirli ortamda tekrar üretilmiş bir paket/Qt başlangıç uyumsuzluğudur;
sembollerle C++ kaynak satırı düzeyinde teşhis yapıldığı iddia edilmemektedir.

## Windows Olay Günlüğü kanıtı

Application günlüğündeki Event ID 1000, **26.12.2026 15:47:53**:

| Alan | Değer |
|---|---|
| Uygulama | `python.exe`, 3.12.14150.1013 |
| Hatalı modül | `Qt5Core.dll`, 5.15.2.0 |
| Özel durum | `0xc0000409` — native fail-fast |
| Modül ofseti | `0x00000000000204e8` |
| Modül konumu | Projenin `.venv/Lib/site-packages/PyQt5/Qt5/bin/Qt5Core.dll` dosyası |

Faulthandler ayrı denemede `Windows fatal exception: access violation` kaydetti.
Başlangıç denemeleri `QApplication` oluşturma aşamasında, henüz MongoClient veya
QThreadPool işi başlamadan hata verdi. Bazı denemelerde platform eklentisi arama
yolu sanal ortam yerine proje `/plugins` dizinine çözüldü; bağımsız tanılamada
`Could not find the Qt platform plugin` mesajı da alındı. Elle eklenti yolu
verilmesi 5.15.12 için tek başına yeterli olmadı; native hata tekrarlandı.

Olay Günlüğündeki fail-fast kodu ile diğer denemedeki access violation aynı
Windows hata kodu değildir; ikisi Qt başlangıç denemelerinde gözlendi.

## Kontrollü karşılaştırma

Denemeler gerçek veritabanını değiştirmeyen ayrı alt süreçlerde yapıldı.

| Python | PyQt5 | Qt | SIP | Sonuç |
|---|---|---|---|---|
| 3.12.14 x64 | 5.15.12 | 5.15.2 | 12.20.2 | Qt başlangıcı başarısız; fail-fast/AV/eklenti hatası |
| 3.12.14 x64 | 5.15.11 | 5.15.2 | 12.17.1 | Qt açıldı, event loop çalıştı, temiz kapandı |
| 3.12.14 x64 | 5.15.11 | 5.15.2 | 12.20.2 | Qt açıldı, event loop çalıştı, temiz kapandı |

İkinci ve üçüncü satır, SIP'in tek başına arızanın nedeni olmadığını ayırdı.
Python sürümünü değiştirmeye gerek kalmadı. Resmî Python 3.13 yükleyicisi indirilip
PSF Authenticode imzası doğrulandı fakat sistem Python'ı değiştirilmedi/kurulmadı.

Ana ortamda ayrıca şu bağımsız testler geçti:

- Yalnız Qt: QApplication + event loop + kapanış.
- Yalnız PyMongo: yerel gerçek MongoDB ping.
- Yalnız Matplotlib: Agg üzerinde grafik çizimi.
- Qt + Matplotlib + PyMongo importları birlikte: temiz açılış/kapanış.
- Qt'nin yüklediği `Qt5Core.dll` yolu uygulamanın kendi sanal ortamıyla eşleşti.

Makineye ait başka bir Qt DLL'inin yüklendiğine dair kanıt bulunmadı. PyQt5,
Qt5 DLL ve platform eklentisi yolları denetlendi; sistem DLL'leri kopyalanmadı.

## Kalıcı değişiklikler

1. Eski bozuk `.venv` ve çökme ortamı silinmeden ayrı adlarla saklandı.
2. Python 3.12.14 x64 ile temiz `.venv` oluşturuldu.
3. PyQt5 5.15.11, Qt5 5.15.2 ve SIP 12.20.2 sabitlendi. Tam bağımlılık seti
   `requirements.lock.txt` ile yeniden üretilebilir hale getirildi.
4. `app/runtime.py`, Qt importlarından önce paket sürümlerini kontrol eder;
   işlem içindeki Qt eklenti yollarını bu ortama bağlar ve DLL dizinini açık tutar.
5. `baslat.bat` ve VS Code hata ayıklayıcısı aynı `.venv` yorumlayıcısını kullanır;
   PATH üzerindeki başka Python sürümü yanlışlıkla devreye girmez.
6. `faulthandler` açık; sonraki native hatalar `logs/native-crash.log` içine yazılır.
7. Qt işçisi sonucu widget'lara yalnız ana iş parçacığında uygular. Bu, otomatik
   testte thread kimlikleri karşılaştırılarak doğrulandı.
8. Kapanıştaki gecikmiş hatırlatma işi için pencereye bağlı, durdurulabilir QTimer
   kullanıldı. Kapanmış pencereye işçi sonucu uygulanmaz. MongoClient, işçiler
   bitmeden kapatılmaz. Slot callback hatası da kullanıcıya güvenli hata olarak döner.

Qt sürüm sorununun çözümü, hata penceresini veya native istisnayı bastırmak
değildir. Windows korumaları ve PowerShell yürütme politikası değiştirilmedi.
Tanılama alt süreçlerindeki Windows ErrorMode, yalnız hatalı süreçlerin modal
hata kutusunda takılmadan çıkış kodunun ölçülmesi içindir; üretim başlangıcında
bu ayar kullanılmaz.

## Tekrar doğrulama

```powershell
.\kurulum.bat --check-only
.\.venv\Scripts\python.exe -m scripts.diagnose_runtime --platform windows
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\baslat.bat --demo --smoke-test
```

Ana Panel, Abonelikler, Faturalar/Ödemeler, Raporlar ve Ayarlar native Windows
platformuyla açıldı. Görüntüler `test-results/smoke-0.png`–`smoke-4.png` altında.
Minimal Qt eklentisinde yazıların çizilmediği gözlendiğinden görsel değerlendirme
minimal ekran görüntülerine dayandırılmadı; native Windows çıktıları kullanıldı.

Mevcut SQLite dosyası ve gerçek MongoDB kullanıcı kayıtları bu çökme tanılaması
sırasında değiştirilmedi. CRUD testleri benzersiz `fatura_test_*` veritabanlarında,
sunum kontrolleri ayrı demo veritabanında yürütüldü.
