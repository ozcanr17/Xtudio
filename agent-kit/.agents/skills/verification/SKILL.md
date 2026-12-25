---
name: verification
description: Teslim, yayın, devralınan iş veya birden çok katmana yayılan değişiklikte tamamlanma iddialarını güncel kanıta bağla. Test seçimini baştan yapmadan kanıt boşluklarını kapat.
---

# Teslimden önce kanıtı denetle

**İddia ile kanıtı eşleştir.** Her önemli kabul ölçütü için hangi gözlemin onu yanlışlayabileceğini sor. Önce bu görevde zaten elde edilen sonuçları kullan. Son değişiklik o sonucu geçersiz kıldıysa yalnız ilgili kısmı yeniden doğrula.

| İddia | Gerekli gözlem |
|---|---|
| Testler geçti | Gerçek komut tamamlandı, çıkış durumu ve özet okundu, beklenen testler bulundu. Atlananları ayır. |
| Kullanıcı işlemi tamamlayabiliyor | Normal girişten başlayan akış ve kullanıcıya yansıyan sonuç gözlendi. |
| Kaydedildi | Yeniden açılan veride hem beklenen değişiklik hem korunan değerler var. |
| Paket çalışıyor | Teslim edilecek arşiv temiz yere çıkarıldı ve hedef ortamda içindeki başlatıcı denendi. |
| Hızlandı | Aynı koşullarda önce ve sonra ölçüldü, doğruluk ve iş yükü eşdeğer. |

**Bağımsız kontrol.** Risk yüksekse aynı çözümü tekrar okumak yerine dış bir tüketici, ayrı bir örnek ya da beklenen sonucu bağımsız hesaplayan bir kontrol kullan. Başka bir kişi veya ajanın raporunda sürümü, çıktıyı ve kapsamı kontrol et. Gerekmiyorsa ikinci bir ajan açma.

**Yanlış yeşile dikkat.** Hiç test bulunmaması, yalnız derlemenin geçmesi, eski çıktının açılması, eksik veri veya geçici taklitler başarıyı daraltır. Başarısızlık ile araç eksikliğini ayrı bildir. Yayın işlemini yalnız yetki verildiyse yap.

**Kapanış.** Sonuç, onu gösteren somut kanıt ve kalan önemli sınırı yaz. Kapsam dar ise örneğin “İki arama testi geçti. Grafik oturumunda klavye kullanımı denenmedi.” Tüm kontrolleri yeniden çalıştırmayı bir kapanış şartına dönüştürme.
