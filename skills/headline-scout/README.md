# headline-scout

Daily news curator for **Reaksiyoner**. Scans six configured sites (FT, LessWrong, Le Monde, Kommersant, Economist, Guardian) and surfaces the day's most magazine-worthy headlines.

## Install (one-time, on the VPS)

```bash
# 1. Python deps
pip install feedparser pyyaml python-dateutil playwright requests
playwright install chromium  # only used as an alt Lightpanda renderer if you want it

# 2. Lightpanda binary
curl -L -o /tmp/lightpanda \
  https://github.com/lightpanda-io/browser/releases/latest/download/lightpanda-x86_64-linux
chmod +x /tmp/lightpanda
sudo mv /tmp/lightpanda /usr/local/bin/lightpanda
lightpanda --version
```

## Manual run

```bash
cd ~/reaksiyoner/skills/headline-scout
python scripts/scrape.py --top 12 --since 24h --out today.json
```

## Daily cron (VPS, runs at 11:00 Istanbul time)

```cron
# /etc/cron.d/reaksiyoner-scout
0 11 * * *  reaksiyoner  cd /home/reaksiyoner/scout && \
    /usr/bin/python3 skills/headline-scout/scripts/scrape.py \
        --top 15 --since 24h --out /tmp/today.json && \
    /home/reaksiyoner/scout/bin/notify-editor.sh /tmp/today.json
```

`notify-editor.sh` is something you write once — typically posts the markdown summary to Telegram/Slack/email so you can pick the headlines from your phone over coffee.

## Editing sources

Open `sources.yml`. Add a new entry like:

```yaml
  - key: nzz
    label: Neue Zürcher Zeitung
    lang: de
    rss:
      - https://www.nzz.ch/recent.rss
    lightpanda:
      enabled: false
    category_bias: [dünya, kültür]
```

Restart nothing — the script reads the file on every run.

## Output

`today.json` schema is documented in `SKILL.md`. The translator skill consumes it directly.
