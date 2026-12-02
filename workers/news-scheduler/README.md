# Външен график за автоматично обновяване на новините

Този Cloudflare Worker е независим допълнителен часовник за новинарския
pipeline на [bgvchisla.com](https://bgvchisla.com). Cloudflare Cron го стартира
на всеки 2 минути (UTC). Общият 14-минутен cooldown ограничава реалните извличания до приблизително 14–16 минути, а Worker извиква GitHub Actions чрез съществуващото
събитие `workflow_dispatch` за `.github/workflows/update-news.yml`.

GitHub schedule остава включен като резервен trigger. Двата механизма използват
общ 14-минутен cooldown: Worker проверява последните GitHub изпълнения, а самият
workflow пропуска ненужно извличане, ако предишното успешно изпълнение е било
преди по-малко от 14 минути.

## Защити

- Преди dispatch Worker проверява последните изпълнения на workflow за branch
  `main`. Ако има run със статус `queued`, `in_progress`, `waiting`,
  `requested` или `pending`, пропуска новото стартиране.
- Ако последното завършено изпълнение е успешно и е по-ново от 14 минути,
  Worker пропуска dispatch.
- След неуспешно изпълнение Worker опитва отново при следващия Cron цикъл.
- GitHub Actions запазва собствената си `news-pipeline` concurrency група.
- GET заявката към GitHub има ограничени повторни опити при временни грешки.
- POST dispatch заявката умишлено не се повтаря автоматично: при изгубен HTTP
  отговор резултатът може да е неопределен и повторението може да създаде
  дублирано изпълнение. Следващият Cron цикъл проверява активните изпълнения.
- Токенът се съхранява като Cloudflare Worker secret и никога не се записва в
  кода или логовете.

## Необходими GitHub права

Създай fine-grained Personal Access Token само за repository
`bgvchisla/bgvchisla` със следните repository permissions:

- **Actions: Read and write**

Не са необходими Contents, Administration или други права за този Worker.
Не поставяй токена в GitHub, commit, issue или чат.

## Активиране в Cloudflare

След merge на PR:

1. Влез в Cloudflare и отвори **Workers & Pages**.
2. Отвори терминал в `workers/news-scheduler` и изпълни `npx wrangler login`.
3. Деплойни Worker-а с `npx wrangler deploy`.
4. Веднага добави GitHub токена като secret:
   `npx wrangler secret put GITHUB_TOKEN`.
   Постави токена само в интерактивния prompt на Wrangler.
5. В Cloudflare Dashboard отвори Worker-а и провери **Settings → Triggers**.
   Трябва да има Cron Trigger `*/2 * * * *`.
6. В **Logs / Observability** провери първите изпълнения. Успешното стартиране
   записва `action: "dispatched"`; ако вече има активен run или скорошен успех,
   записва `action: "skipped"`.

Конфигурацията в `wrangler.toml` е източникът на истината за Cron Trigger.
Не добавяй паралелен график ръчно в Dashboard.

## Проверка и приемане

След активиране провери поне 4 последователни цикъла:

- Worker Cron се изпълнява през 2 минути; общият cooldown допуска реално извличане приблизително през 14–16 минути.
- GitHub Actions получава по едно стартиране, когато няма активен run и
  последният успешен run е по-стар от 14 минути.
- Новинарският workflow завършва успешно.
- `https://bgvchisla.com/news.json` се обновява и показва очакваните
  `updated_at`, `last_checked_at`, `feed_status` и хронологичен ред.

Самото създаване или merge-ване на PR не активира Worker-а. Реалното
обновяване през външния график започва едва след Cloudflare deployment и
добавяне на `GITHUB_TOKEN`.
