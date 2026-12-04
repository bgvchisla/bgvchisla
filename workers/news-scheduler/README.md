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
- Worker проверява директно production `news.json`: възраст на проверката,
  минимум 80% успешни източници, непразен списък и низходяща хронология.
- Ако production данните са актуални и здрави, Worker пропуска ненужен dispatch.
- Ако production данните са остарели или невалидни, Worker проверява историята
  на GitHub Actions и спазва 14-минутната защита срещу дублиране.
- Ако последното завършено изпълнение е успешно и е по-ново от 14 минути,
  Worker изчаква следващия Cron цикъл.
- След неуспешно изпълнение Worker опитва отново при следващия Cron цикъл.
- GitHub Actions запазва собствената си `news-pipeline` concurrency група.
- GET заявката към GitHub има ограничени повторни опити при временни грешки.
- POST dispatch заявката умишлено не се повтаря автоматично: при изгубен HTTP
  отговор резултатът може да е неопределен и повторението може да създаде
  дублирано изпълнение. Следващият Cron цикъл проверява активните изпълнения.
- Токенът се съхранява като Cloudflare Worker secret и никога не се записва в
  кода или логовете.

## Необходими GitHub и Cloudflare права

Добави следните GitHub repository secrets в
**Settings → Secrets and variables → Actions**:

- `CLOUDFLARE_WORKERS_API_TOKEN` — отделен Cloudflare Account API token с
  **Workers Scripts:Edit**. Не разширявай Pages токена, ако той има по-тесен
  обхват.
- `CLOUDFLARE_ACCOUNT_ID` — Cloudflare Account ID (вече се използва от
  production Pages deployment).
- `NEWS_SCHEDULER_GITHUB_TOKEN` — fine-grained Personal Access Token,
  ограничен само до `bgvchisla/bgvchisla`, с **Actions: Read and write**.

Не поставяй токени в чат, код, commit или логове. Тези права са минималните
необходими за Worker deployment и GitHub workflow dispatch.

## Автоматично активиране

Workflowът
`.github/workflows/deploy-news-scheduler.yml` деплойва Worker-а след merge
на промени в `workers/news-scheduler/**` към `main`, както и при ръчно
стартиране от GitHub Actions.

Workflowът:
1. Проверява дали трите необходими GitHub secrets са налични.
2. Деплойва Worker-а с Wrangler.
3. Зарежда `NEWS_SCHEDULER_GITHUB_TOKEN` в Cloudflare Worker като secret
   `GITHUB_TOKEN`, без да записва стойността в логовете.

Cron Trigger `*/2 * * * *` се задава от `wrangler.toml`. Не добавяй втори
график ръчно в Cloudflare Dashboard.

Ако deploymentът спре на credential validation, добави липсващия secret.
Ако Cloudflare откаже токена, провери дали има **Workers Scripts:Edit**.
Това е отделен workflow и не блокира production Pages deployment-а.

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
