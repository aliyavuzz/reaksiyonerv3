# Frontmatter şablonu

`realist-translator` çıktısının ilk parçası bu frontmatter olmalı. Boş bırakılmaması gereken alanlar **(zorunlu)**, "admin agent dolduracak" notu olanlar boş bırakılabilir.

```yaml
---
id: draft-<slug>              # zorunlu — admin agent a01..a99 şemasına çevirecek
fmt: <format-key>             # zorunlu — bu-hafta | saha | yorum | belgesel
                              #          | soylesi | veri | sutun | uzun
                              #          | manifest | kupon
category: <category-key>      # zorunlu — dünya | siyaset | tarih | ekonomi
                              #          | teknoloji | bilim | kültür | savaş
title: "<Türkçe başlık>"      # zorunlu — özgününe sadık ama Türkçe akıcı
lead: "<2-3 cümle teaser>"    # zorunlu — ana sayfada görünen özet
writer: çeviri                # çevirilerde her zaman "çeviri"; editör değiştirebilir
date: "<DD MMMM YYYY>"        # zorunlu — Türkçe ay adıyla, örn. "20 Mayıs 2026"
readMin: <integer>            # zorunlu — okuma süresi (Türkçe metnin kelime sayısı / 200, yuvarla)
cover: ""                     # opsiyonel — editör seçecek; / ile başlayan path
coverLabel: "<görsel anlatımı>"  # opsiyonel — varsa özgünün caption'ı
source:
  url: <orijinal url>         # zorunlu
  outlet: <Financial Times | Le Monde | …>   # zorunlu
  author: <orijinal yazar>    # zorunlu
  original_title: "<özgün başlık>"           # zorunlu
  original_lang: <en | fr | ru | …>          # zorunlu
  original_published: <YYYY-MM-DD>           # zorunlu
translator_notes:             # opsiyonel — her not bir madde
  - "<not 1>"
  - "<not 2>"
ana_sayfa:                    # opsiyonel — admin agent doldurur, editör değiştirir
  teaser_type: <image|split|typo|tileRow|briefing>
  bgColor: "#"
  color: "#"
  textPosition: "<bottomleft|topleft|middle>"
  titleSize: "<default|medium|large>"
---
```

## fmt → kategori örnek eşlemeleri

| fmt | tipik kategori |
| --- | --- |
| belgesel | dünya, siyaset, savaş, ekonomi |
| yorum | siyaset, ekonomi, kültür, teknoloji |
| veri | ekonomi, bilim, dünya |
| saha | dünya, kültür, savaş |
| sutun | tarih, kültür, siyaset |
| uzun | dünya, tarih, bilim |
| soylesi | her şey |
| manifest | yayın evi ile ilgili — çeviri olmaz |
| bu-hafta | derleme — çeviri için uygun değil |
| kupon | spor — Reaksiyoner için marjinal |

## readMin formülü

```
Türkçe gövdedeki kelime sayısı / 200, en yakın tam sayıya yuvarla.
Görseller varsa +1 ekle.
```

## Slug üretimi

`id: draft-<slug>` alanında slug şöyle üretilir:

1. Türkçe başlığı küçük harfe çevir.
2. Türkçe karakterleri ASCII'ye düşür: ç→c, ğ→g, ı→i, ö→o, ş→s, ü→u.
3. Alfasayısal olmayanı `-` yap, baş/sondaki tireleri at.
4. İlk 50 karakteri al.

Örnek:
- Başlık: *"Pasifik'te yeni güvenlik mimarisi: Üç başkentin sessiz mutabakatı"*
- Slug: `pasifik-te-yeni-guvenlik-mimarisi-uc-baskentin`
- id: `draft-pasifik-te-yeni-guvenlik-mimarisi-uc-baskentin`
