---
name: project-memory
description: Yarım iş devralırken, oturum sonlandırırken veya doğrulanmış bir dersin sonraki görevlerde yeniden kullanılacağı durumlarda ilgili notu güncelle.
---

# Kaldığın yerden güvenle devam et

**Devralma.** Önce son talebi ve mevcut devir notunu karşılaştır. İlgili kodun, yerel değişikliklerin ve test ortamının hâlâ notla uyuşup uyuşmadığını denetle. İşaret edilen ilk açık noktadan devam et. Eski not yeni isteğin veya geçerli proje talimatının önüne geçmez.

**Tek bilgi, tek yer.** Projede aynı işi yapan dosya varsa onu kullan. Bu paketle gelen şablonlar isteğe bağlıdır. Aşağıdaki yollar proje köküne göredir.

| Bilgi | Önerilen yer |
|---|---|
| Amaç, kısıt ve çalıştırma | `PROJECT.md` |
| Kalıcı tasarım ilkeleri ve sorumluluklar | `DESIGN.md` |
| Şu anki durum, son kanıt ve ilk açık adım | `HANDOFF.md` |
| Tekrarlanabilen hata ve sınırı | `.agents/memory/known-issues.md` |
| Yeniden kullanılabilir, sınanmış ders | `.agents/memory/lessons.md` |
| Önemli kararın gerekçesi ve yeniden ele alma koşulu | `.agents/memory/decisions.md` |

**Öğrenme.** Bir hatadan sonra hangi erken kontrolün onu yakalayacağını sor. Dersi yalnız geçerli olduğu koşulla birlikte kaydet. Bir sonraki benzer görevde o koşulu doğrula. Otomatik test yeterliyse notta testin yerini göstermek yeterlidir. Yerel tercihi evrensel kurala dönüştürme.

**Güncelleme.** Bitmiş adımı devir listesinden çıkar. Çelişen, yinelenen veya geçersiz bilgiyi düzelt. Çıktı yığınları, özel veri, anahtarlar ve konuşma geçmişi ekleme. Sadece inceleme isteniyorsa izinsiz not yazma. Basit bir iş bittiğinde kalıcı bilgi yoksa dosya oluşturma.
