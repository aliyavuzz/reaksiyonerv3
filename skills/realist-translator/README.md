# realist-translator

Reaksiyoner'in yabancı dilden Türkçeye çeviri skill'i. Bir tek prensibi var: **eksiksiz, realist, akıcı**.

## Dosyalar

| Dosya | İçerik |
| --- | --- |
| `SKILL.md` | Skill'in çağrı tetikleyicileri, giriş/çıkış sözleşmesi, davranış kuralları |
| `style-guide.md` | Reaksiyoner ev içi çeviri stili — sayı/tarih/tırnak/şehir adı kararları |
| `frontmatter-template.md` | Çıktı MD'sinin frontmatter şeması (`data.jsx`'e uyumlu) |

## Pipeline

```
headline-scout  →  today.json
                       │
                       ▼ (editör 3-5 başlık seçer)
                       │
realist-translator  ←  seçilen item'lar (URL + meta)
                       │
                       ▼
                  draft.md (frontmatter + Türkçe gövde)
                       │
                       ▼
                  admin-agent (skill'in dışı, VPS'te ayrı süreç)
                       │
                       ▼
                  git push → Cloudflare → site
```

## Manuel kullanım

Skill'i çağırmadan elle çevirmek istersen:

```bash
# Astro/Hugo repo'sunda
mkdir -p content/posts
# realist-translator çıktısını şuraya koy:
content/posts/draft-pacific-security.md
```

Frontmatter'daki `id: draft-<slug>` ön ekini admin agent `a23`, `a24`... gibi sıralı bir id'ye dönüştürecek.

## Kalite kontrolü

Çevirinin sonunda skill her zaman bir rapor basar (paragraf sayısı, sayı eşleşmesi, eksik kalan...). Rapor ✓ değilse skill çevirinin "hazır" olduğunu söylemez. Bunu zorla — yarım çeviriyi yayına gönderme.
