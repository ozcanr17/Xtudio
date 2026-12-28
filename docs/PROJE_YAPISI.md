# Proje yapısı

Bir Xtudio projesi sıradan bir klasördür. Klasörü kopyalarsan projenin tamamını kopyalamış olursun. Bu düzen **0.5.0 sürümünden beri sabittir** ve biçim numarası `project.json` içindeki `version` alanında durur (şu an **1**).

## Verdiğimiz söz

1. Bu sayfadaki klasör, dosya ve alan adları değişmez. Yeni sürüm yalnız **ekleme** yapar.
2. Eski projeyi açmak hiçbir dosyayı değiştirmez. Dosya yalnız sen bir şeyi değiştirince yazılır.
3. Uygulama tanımadığı bir alan görürse silmez, olduğu gibi geri yazar.
4. Biçimin değişmesi bir gün zorunlu olursa numara artar. Uygulama önce projenin tamamını `.studio/yedek/` içine ZIP olarak yedekler, sonra dönüştürür.
5. Daha yeni bir Xtudio ile dönüştürülmüş proje eski sürümde açılmaz ve hiçbir dosyasına dokunulmaz.

Bu maddeler `tests/test_project_format.py` ile her sürümde denenir. Test, `tests/formats/0.5.0` klasöründeki gerçek 0.5.0 projesini kullanır. **Yeni sürüm yayımlarken o sürümle üretilmiş bir örnek de bu klasöre eklenir, eskiler silinmez.**

## Senin yazdıkların

| Yer | İçinde ne var |
|---|---|
| `project.json` | Projenin adı, kimliği, biçim numarası ve test sırası |
| `test_cases/` | Testler. Her test bir `.json` dosyası, kodla yazılan testin yanında aynı adlı `.py` dosyası |
| `test_suites/` | Setler: hangi testler, hangi sırayla, kaç kez |
| `shared_steps/` | Adım setleri |
| `objects/web/` | Testlerde kullanılan web nesneleri |
| `objects/windows/` | Testlerde kullanılan Windows nesneleri |
| `objects/vision/` | Eski görsel nesneler. Yeni görseller `images/` içindedir |
| `configuration/web_catalog.json` | Nesneler ekranındaki ağaç: siteler, sayfalar, gruplar, değişken adları ve sayfa bilgileri. Benzerler grubu `role: family` olan bir nesnedir, seçicisinde `many: true` bulunur. `look` düğmenin sayfadaki yerini ve simgesini, `kin` benzerlerini bulan seçiciyi tutar |
| `images/` | Görseller: her görselin resmi ve ayarları (`.json`). Görsel grubunun öbür görselleri `alternatives` listesinde, onların tıklama noktaları `offsets` içindedir |
| `regions/` | Ekranda aranacak bölgeler |
| `sounds/` | Bilgisayardan kaydedilen sesler: her sesin `.wav` dosyası ve ayarları (`.json`). Eski projelerde ilk ses kaydedilince oluşur |
| `variables/` | `variables/global.json` ortak değişkenler, `variables/environments/` ortamlara göre değişkenler |
| `variables/environments/local.json` | Yalnız bu bilgisayardaki değerler. Proje paylaşılırken sorulmadan eklenmez |
| `resources/test_data/` | Testlerin okuduğu Excel, CSV, JSON ve TXT dosyaları |
| `resources/` | Diğer dosyalar: belgeler, şablonlar, karşılaştırma görüntüleri |
| `libraries/` | Python işlevleri |
| `configuration/` | `configuration/browser.json`, `configuration/execution.json`, `configuration/vision.json`, `configuration/windows.json`: projenin tarayıcı, çalıştırma, görsel ve Windows ayarları |

## Uygulamanın ürettikleri

Silinirlerse testlerin çalışmasına engel olmaz.

| Yer | İçinde ne var |
|---|---|
| `reports/` | Koşum sonuçları |
| `screenshots/` | Ekran görüntüleri, `videos/` altında koşu videoları |
| `logs/` | Koşum günlükleri |
| `downloads/` | Testlerin indirdiği dosyalar |

## Bu bilgisayara özel çalışma dosyaları

`.studio/` klasöründedir, proje paylaşılırken gitmez: `.studio/draft.json` kayıt taslağı, `.studio/schedules.json` zamanlamalar, `.studio/schedule_results.json` son zamanlı sonuçlar, `.studio/addresses.json` son yazılan adresler, `.studio/yedek/` biçim yedekleri.

## Kayıtların ortak kuralı

- Her kayıtta değişmeyen bir `id` vardır. Test, nesne, görsel ve adım seti birbirine bu kimlikle bağlanır; adı değişince bağ kopmaz.
- Test ve adım seti: `id`, `case_id`, `name`, `mode` (`steps` veya `python`), `steps`, istenirse `description`, `tags`, `timeout`, `data`, `script`.
- Adım: `id`, `action`, `target`, `params`, `enabled`, istenirse `name`, `level`, `store`, `retries`, `timeout`.
- Set: `id`, `name`, `cases`, `repeat`, `stop_on_failure`.
- Nesne: `id`, `key`, `name`, `engine`, `locator`, `alternatives`, `metadata`.
- Görsel: `id`, `key`, `name`, `file`, `similarity`, `scales`. Bölge: `id`, `key`, `name`, `type`, `rect`.
- Dosyalar UTF-8 yazılır. Yazma yarıda kesilirse eski dosya bozulmadan kalır.

## Proje dışında duranlar

| Ne | Nerede |
|---|---|
| Uygulama ayarları | Kayıt defteri, `HKEY_CURRENT_USER\Software\Xtudio` |
| Projesiz taslak, uygulamanın tarayıcı profili | `%APPDATA%\Xtudio\Xtudio` |
| Kayıtlı parolalar (şifreli) | `%LOCALAPPDATA%\Xtudio\passwords.json` |
| Güncellemeden önce alınan yedekler | `%LOCALAPPDATA%\Xtudio\yedek` |

Bunların hiçbiri program klasöründe durmaz. Bu yüzden programı güncellemek onları etkilemez.
