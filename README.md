# RPA Studio X

Windows masaüstü, web ve görüntü testleri için yerel otomasyon IDE’si.

## Başlatma

- Hazır portable klasörde `start.bat` dosyasına çift tıklayın. Web testleri için Chrome veya Edge kullanılabilir.
- Kaynak geliştirme ortamında Python 3.13 x64 ile bir kez `setup_dev.bat` çalıştırın. Ardından `start.bat` ile IDE’yi açın.
- `doctor.bat --interactive` yerel tarayıcıyı, çalışma ortamını ve ekran yakalamayı kontrol eder.

## Nesne tarama

Studio **Nesneler** sekmesinde web hedefiyle açılır. Adresi açtıktan sonra **Tara**, **Canlı Tarama** veya **Tıklayarak Seç** ile nesne toplayın. Başlıktaki **Ayarlar** penceresinden tarayıcıyı, açılış sayfasını, ekranı, tarama kapsamını ve görünümü değiştirebilirsiniz.

Soldaki ağaç nesneleri sayfa, iframe ve açılır panel altında toplar. Nesneleri aralarındaki çizgiyi izleyerek taşıyabilir ve sağ tık menüsünden silebilirsiniz. **Katalog adını değiştir** komutu Python değişken adlarını yeniden üretir.

Seçilen nesnenin yanında **Oku**, **Kontrol** ve türüne göre **Seç**, **Değer Ata** veya **Tıkla** görünür. **Göster** hedefte ince sarı çerçeve çizer. Ayrıntılı işlemler **İşlem** sekmesindedir.

**Kayıt → Kaydı Durdur** ile işlemleri ve aralarındaki süreleri taslağa alın. **Kayıt** sekmesinde adımları ve beklemeleri düzenleyebilir, kaydetmeden çalıştırabilir veya Python dosyası olarak dışa aktarabilirsiniz.

## İlk test

1. Pencerenin sağındaki klasör simgesinden **Örnek projeyi aç** veya **Yeni proje** seçin.
2. Taranan nesnede **İşlem → Teste ekle** seçin. Hazır bir testi **Testler** sekmesinden de açabilirsiniz.
3. **Testi çalıştır** ile başlayın. Sonuçlar ve HTML rapor bağlantısı **İşlem Geçmişi** sekmesinde görünür.

Dişli simgesindeki **Görünüm → Yazı tipi ve ölçek…** seçeneğiyle Noto Sans ağırlığını, yazı boyutunu, arayüz ölçeğini ve temayı değiştirebilirsiniz.

Canlı tarama, öğeye göre manipülasyonlar, ses, renk ve hareketli görüntü seçenekleri [Inspector ve test yazımı](docs/WORKFLOW.md) kılavuzunda açıklanır.

## CLI

```bat
runtime\python\python.exe -m automation run --project "projects\Studio Demo" --suite smoke --headless
runtime\python\python.exe -m automation validate --project "projects\Studio Demo"
```

Kaynak dizininde aynı komutların başında `py -3.13` kullanın. Çıkış kodları PASS `0`, FAIL `1`, ERROR `2`, SKIP `3`, CANCELLED `130`. Ayrıntılar [API](docs/AUTOMATION_API.md), [dağıtım](docs/OFFLINE_DEPLOYMENT.md), [test raporu](docs/TEST_REPORT.md) ve [bilinen sınırlar](docs/KNOWN_ISSUES.md) içinde yer alır.
