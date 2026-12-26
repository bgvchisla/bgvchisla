#!/usr/bin/env python3
"""Generate llms.txt, a plain-text map of the site for AI agents.

Reads sitemap.xml for the canonical page list and analizi/articles.json for
analysis titles, so the file follows the site instead of being hand-edited.
Run after publishing an analysis or adding a topic page:

    python scripts/generate_llms_txt.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://bgvchisla.com"

# One-line description per canonical path. Pages missing here still appear,
# with their URL only, so a new page is never silently absent from the map.
DESCRIPTIONS = {
    "/": "Начална страница: ключови показатели за България с период, статус и източник.",
    "/tseni-i-inflatsia/": "Цени и инфлация: ИПЦ и ХИПЦ, месечна и годишна динамика, потребителски групи (НСИ, Евростат).",
    "/dalg-i-byudzhet/": "Дълг и бюджет: дефицит по КФП, държавен дълг по регистъра на МФ и по-широки обхвати, прогнози.",
    "/pazar-na-truda/": "Пазар на труда: заетост, безработица и средна брутна заплата (НСИ), регистрирана безработица (Агенция по заетостта).",
    "/banki/": "Банки: кредити и депозити по сектори, лихви по нов бизнес, качество на активите (БНБ).",
    "/dohodi-bednost-pensii/": "Доходи, бедност и пенсии: линия на бедност, EU-SILC, минимална и средна пенсия (НСИ, НОИ).",
    "/ikonomika-i-bvp/": "Икономика и БВП: реален и номинален растеж, двигатели на растежа, прогнози (НСИ).",
    "/balgaria-v-es/": "България в ЕС: БВП и потребление на човек по PPS, цени спрямо Съюза (Евростат).",
    "/demografia/": "Демография: население, възрастова структура, раждания, умирания и миграция (НСИ).",
    "/regioni/": "Региони: шестте района NUTS 2 и 28-те области по население, заплати, заетост и образование (НСИ).",
    "/biznes-klimat/": "Бизнес климат: месечни анкетни оценки и очаквания на предприятията (НСИ), не измерено производство.",
    "/kalkulator/": "Калкулатор за натрупана инфлация: колко струва днес сума от избран минал период.",
    "/analizi/": "Анализи: редакционни анализи по официални данни, с регистър на твърденията и първоизточници.",
    "/en/": "English summary page: key official indicators for Bulgaria. The Bulgarian version is updated first and prevails.",
    "/advertise": "Реклама на сайта.",
    "/privacy": "Политика за поверителност.",
}

HEADER = """# България в числа (bgvchisla.com)

> Официални данни за България, обяснени разбираемо: инфлация, държавен дълг и бюджет, заплати и пазар на труда, банки, пенсии и бедност, икономика, демография и България в ЕС. Всяко число е с период, статус (предварително или окончателно) и първоизточник: НСИ, Министерство на финансите, БНБ, НОИ и Евростат.

## Как да цитирате

- Цитирайте числото заедно с периода, източника и статуса му, например: „Годишната инфлация е 5,9% по ИПЦ през ноември 2026 г., по окончателни данни на НСИ (bgvchisla.com)“.
- Различните показатели имат различен обхват и не са взаимозаменяеми: ИПЦ срещу ХИПЦ, държавен дълг по регистъра на МФ срещу консолидиран дълг на сектор „Държавно управление“, средна срещу медианна заплата. Страниците обясняват разликите, не ги смесвайте.
- Предварителните оценки се обозначават като такива и подлежат на ревизия от институцията.
- Българската версия се обновява първа и е референтната; английската страница /en/ е резюме.

## Теми
"""

FOOTER = """
## Данни в машинно четим вид

- [Инфлация](https://bgvchisla.com/inflation.json): ИПЦ и ХИПЦ, история и потребителски групи (НСИ).
- [Дълг и бюджет](https://bgvchisla.com/debt-budget.json): КФП, държавен дълг и прогнози (МФ).
- [Пазар на труда](https://bgvchisla.com/labour-market.json): заетост, безработица и заплати (НСИ).
- [Банки](https://bgvchisla.com/banking.json): парична статистика и салда по сектори (БНБ).
- [RSS](https://bgvchisla.com/feed.xml): новини и анализи.
- [Sitemap](https://bgvchisla.com/sitemap.xml): всички канонични страници с дати на обновяване.
"""


def sitemap_paths(root: Path) -> list[str]:
    sitemap = (root / "sitemap.xml").read_text(encoding="utf-8")
    paths = []
    for loc in re.findall(r"<loc>([^<]+)</loc>", sitemap):
        path = loc.removeprefix(BASE_URL) or "/"
        if path not in paths:
            paths.append(path)
    return paths


def analysis_lines(root: Path) -> list[str]:
    registry_path = root / "analizi" / "articles.json"
    if not registry_path.is_file():
        return []
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    lines = []
    for item in registry:
        slug = str(item.get("slug") or "").strip()
        title = str(item.get("title") or "").strip()
        if slug and title:
            lines.append(f"- [{title}]({BASE_URL}/analizi/{slug}/)")
    return lines


def render_llms_txt(root: Path) -> str:
    paths = sitemap_paths(root)
    topic_paths = [p for p in paths if not p.startswith("/analizi/") or p == "/analizi/"]
    lines = [HEADER.rstrip("\n")]
    for path in topic_paths:
        description = DESCRIPTIONS.get(path, "")
        label = path if path != "/" else "Начало"
        suffix = f": {description}" if description else ""
        lines.append(f"- [{label}]({BASE_URL}{path}){suffix}")
    analyses = analysis_lines(root)
    if analyses:
        lines.append("\n## Анализи\n")
        lines.extend(analyses)
    lines.append(FOOTER.rstrip("\n"))
    return "\n".join(lines) + "\n"


def main() -> None:
    target = ROOT / "llms.txt"
    target.write_text(render_llms_txt(ROOT), encoding="utf-8")
    print(f"Записан е {target}")


if __name__ == "__main__":
    main()
