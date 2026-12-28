# Xtudio

Windows masaüstü, web ve görüntü testleri için yerel otomasyon IDE’si.

## Başlatma

- Hazır klasörde `Xtudio.exe` dosyasına çift tıklayın. Kurulum gerekmez; bilgisayarda Chrome veya Edge yoksa paketteki Chromium kullanılır.
- Kurulu Xtudio'yu güncellemek için yeni ZIP'i boş bir klasöre çıkarıp içindeki `Kur.bat` dosyasını açın. Projeler, ayarlar ve parolalar yerinde kalır. Ayrıntısı [dağıtım belgesinde](docs/DEPLOYMENT.md), projelerin düzeni [proje yapısı](docs/PROJE_YAPISI.md) belgesindedir.
- Kaynak geliştirme ortamında Python 3.13 x64 ile bir kez `scripts\setup_dev.bat` çalıştırın. Ardından `start.bat` ile IDE’yi açın.
- `scripts\doctor.bat --interactive` yerel tarayıcıyı, çalışma ortamını ve ekran yakalamayı kontrol eder.

- `py -3.13 scripts\desktop_shortcut.py` masaüstüne logolu bir kısayol koyar. Klasörü taşırsanız yeniden çalıştırın.

Hazır paketler [sürümler sayfasındadır](https://github.com/ozcanr17/Xtudio/releases). Program imzalı olmadığı için Windows ilk açılışta uyarabilir.

## Beş dakikada ilk test

1. **Nesneler** ekranında sitenin adresini yazıp **Aç** düğmesine basın.
2. **Kayıt** ekranında **Kaydı başlat** deyin, sitede denemek istediğiniz işi yapın, kaydı durdurun.
3. **Teste aktar** ile testi oluşturun.
4. Son adımın altına bir kontrol ekleyin, örneğin **Sayfada yazı var mı**.
5. **F5** ile çalıştırın. Hata olursa adımın yanındaki sonuca tıklayın; nedeni, çözümü, ekran görüntüsü ve videosu oradadır.

## Nesne tarama

**Nesneler** ekranında adresi yazıp **Aç** düğmesine basın. **Tara** açık sayfayı bir kez tarar, **Canlı tarama** gezindikçe ağacı günceller, **Tıklayarak seç** sayfada tıkladığınız nesneyi seçer, **Çoklu seç** siz durdurana kadar her tıkladığınızı ekler.

Ağaç nesneleri site, sayfa, site içi pencere ve gruplara ayırır. Sürükleyerek veya Alt ile ok tuşlarıyla taşıyabilir, F2 ile adlandırabilir, Delete ile silebilir, Ctrl+Z ile geri alabilirsiniz.

Seçilen nesnenin güncel bilgileri ve türüne uygun işlemler sağdadır. **Şimdi çalıştır** işlemi sayfada dener, **Teste ekle** adım olarak kaydeder, **Göster** nesneyi sayfada çerçeveler.

## Kayıt

**Kaydı başlat** ile tarayıcıda yaptıklarınız adımlara dönüşür. Bir adımı seçip sağda düzenleyin, **Taslağı oynat** ile deneyin, **Teste aktar** ile teste taşıyın.

## Testler

Testler adım adım, kod yazmadan hazırlanır. İsteyen **Görünüm > Kod görünümü** ile aynı testi kod olarak da görür. **Testi çalıştır** sonuçları adımların yanında gösterir; başarısız adımın nedeni listenin altında yazar. Geçmiş çalıştırmalar, ekran görüntüleri ve dışa aktarma **Koşum** ekranındadır.

Testler **test setlerinde** birleşip sırayla çalışır. **Koşum** ekranındaki takvim düğmesi bir testi veya seti seçilen gün ve saatte başlatır.

Excel, CSV veya JSON dosyasındaki her satır için test yinelenebilir. PDF içindeki yazı ve API yanıtları da adım olarak kontrol edilir.

Ekranların ayrıntısı [kullanım kılavuzunda](docs/KULLANIM.md), kod yazımı [API belgesindedir](docs/AUTOMATION_API.md).

## Klasörler

| Klasör | İçeriği |
| --- | --- |
| `app/ui` | Ekranlar: `shell` ana pencere, `components` ortak parçalar, `objects`, `steps`, `editors`, `pages` |
| `app/projects`, `app/browser` | Proje dosyaları ve sonuçlar; tarayıcı oturumu, katalog ve kayıt |
| `automation` | Çalıştırma motoru, Python API'si ve komut satırı |
| `examples` | Çevrimdışı örnek site ve örnek Windows uygulaması |
| `scripts` | Kurulum, tanılama, kısayol ve paketleme |
| `docs`, `tests` | Belgeler ve testler |

`.dev`, `dist`, `projects` ve `logs` yerelde oluşur, depoya girmez.

## CLI

```bat
runtime\python\python.exe -m automation run --project "projects\Studio Demo" --suite smoke --headless
runtime\python\python.exe -m automation validate --project "projects\Studio Demo"
```

Kaynak dizininde aynı komutların başında `py -3.13` kullanın. Çıkış kodları PASS `0`, FAIL `1`, ERROR `2`, SKIP `3`, CANCELLED `130`. Ayrıntılar [API](docs/AUTOMATION_API.md), [dağıtım](docs/DEPLOYMENT.md) ve [bilinen sınırlar](docs/KNOWN_ISSUES.md), [bütün işlemler](docs/denetim/ISLEM_ENVANTERI.md), [lisanslar](docs/LISANSLAR.md) içinde yer alır.
