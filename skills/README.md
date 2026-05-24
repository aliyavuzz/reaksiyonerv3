# Reaksiyoner skills

İki skill, tek pipeline:

```
headline-scout      ──►   günün ilginç başlıkları (today.json)
realist-translator  ──►   seçilen başlıkları MD olarak Türkçe'ye çevirir
```

Her ikisi de **Claude Code / Cowork / Claude Agent SDK** uyumlu, klasik `SKILL.md` formatında. Aynı şekilde Gemini ve Codex CLI tarafında da prompt olarak doğrudan kullanılabilir.

## Klasör yapısı

```
skills/
├── README.md                    (bu dosya)
├── headline-scout/
│   ├── SKILL.md
│   ├── README.md
│   ├── sources.yml              (kaynak havuzu — düzenlemesi kolay)
│   └── scripts/
│       └── scrape.py            (RSS + Lightpanda tarayıcı)
└── realist-translator/
    ├── SKILL.md
    ├── README.md
    ├── style-guide.md           (Reaksiyoner çeviri stili)
    └── frontmatter-template.md  (MD çıktı şeması)
```

## Kurulum (yerel makine — Claude Code)

```bash
# 1) Skill'leri kişisel skill dizinine taşı (veya symlink)
ln -s ~/Desktop/Kitaplar/reaksiyoner/skills/headline-scout       ~/.claude/skills/headline-scout
ln -s ~/Desktop/Kitaplar/reaksiyoner/skills/realist-translator   ~/.claude/skills/realist-translator

# 2) Python bağımlılıkları
pip install feedparser pyyaml python-dateutil playwright requests
playwright install chromium

# 3) Lightpanda binary (paywall'lı kaynaklar için)
# macOS
brew install lightpanda-io/tap/lightpanda
# Linux (VPS)
curl -L -o /tmp/lightpanda \
  https://github.com/lightpanda-io/browser/releases/latest/download/lightpanda-x86_64-linux
chmod +x /tmp/lightpanda && sudo mv /tmp/lightpanda /usr/local/bin/lightpanda
lightpanda --version
```

## Kurulum (VPS — cron'la sabah 11)

```bash
# Aynı pip + lightpanda adımları
# Sonra cron:
sudo tee /etc/cron.d/reaksiyoner-scout >/dev/null <<'EOF'
SHELL=/bin/bash
TZ=Europe/Istanbul
0 11 * * *  reaksiyoner  cd /home/reaksiyoner/reaksiyoner && \
  python3 skills/headline-scout/scripts/scrape.py \
    --top 15 --since 24h --out /tmp/today.json && \
  /home/reaksiyoner/bin/notify-editor.sh /tmp/today.json
EOF
```

`notify-editor.sh` senin sevdiğin kanala iter — Telegram bot, e-posta, Slack webhook. 6 satırlık bir helper, örneği:

```bash
#!/usr/bin/env bash
# notify-editor.sh — pipe today.json's markdown summary to Telegram
TOKEN="$TG_BOT_TOKEN"; CHAT="$TG_CHAT_ID"
SUMMARY="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("\n".join(
  f"{i+1}. *{x[\"source_label\"]}* — {x[\"title\"]} ({x[\"score\"]})\n{x[\"url\"]}"
  for i,x in enumerate(d["items"][:10])))' "$1")"
curl -s "https://api.telegram.org/bot$TOKEN/sendMessage" \
  -d chat_id="$CHAT" -d parse_mode=Markdown --data-urlencode text="$SUMMARY"
```

## Tetikleyici kelimeler

Kelimeyi mesajına koyduğun an Claude doğru skill'i çağırır.

### headline-scout
- "manşetleri çek", "günün haberleri", "tarama yap", "headline tara"
- "yazı bul", "öneri getir", "ilgi çekici yazılar bul"
- "scan the news", "what's worth reading today"

### realist-translator
- "çevir", "Türkçe'ye çevir", "tercüme et"
- "şunu Türkçeye al", "bu yazıyı çevirelim"
- "translate this"

## İki skill'in birlikte kullanımı

```
> manşetleri çek

[scout çalışır, 15 başlık döner]
[en güçlü 5'i ekrana basar, today.json'ı yazar]
[soru: "Hangilerini çeviriye gönderelim?"]

> 1, 3 ve 7'yi çevir

[translator çalışır]
[üç MD dosyası, üç kalite raporu döner]
[soru: "Yayına hazır. Admin agentına geçirelim mi?"]
```

## Çıktıların ana site şemasına uyumu

`data.jsx`'teki `ARTICLES` şemasıyla birebir eşleşmek için:

| `data.jsx` alanı | Skill çıktısındaki frontmatter alanı |
| --- | --- |
| `id` | admin agent doldurur (a01..a99) |
| `fmt` | `fmt` |
| `title` | `title` |
| `lead` | `lead` |
| `writer` | `writer: çeviri` (editör değiştirebilir) |
| `date` | `date` |
| `readMin` | `readMin` |
| `imageLabel` | `coverLabel` |
| `body` | MD gövdesi (paragraflar) |

Yeni alan **`category`** (dünya/siyaset/tarih/...) — bu site tarafında henüz yok ama Ali "kategoriye tıklandığında o kategorinin yazıları gelmeli" dediği için skill çıktısı bu alanı içeriyor. Frontend'de kategori sayfalarını eklerken bu alan üzerinden filtreleyebilirsin.

Ana sayfa teaser görünümü için `ana_sayfa:` bloğu var — admin agent doldurur, editör değiştirir, `FRONT` array'i bu bloklardan üretilir.
